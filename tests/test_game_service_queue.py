import time
import unittest
import tempfile
import threading
import queue
from pathlib import Path
from unittest import mock

from src.services.game_service import GameService


class GameServiceQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(dir="C:\\tmp")
        self.config_path = Path(self.temp_dir.name) / "games_config.json"
        self.manifest_dir = Path(self.temp_dir.name) / "Manifests"
        self.manifest_dir.mkdir()
        self.cover_cache_dir = Path(self.temp_dir.name) / "CoverCache"
        self.cover_cache_dir.mkdir()
        self.failed_covers_path = Path(self.temp_dir.name) / "failed_covers.json"

        self.mock_swapper = mock.Mock()
        self.mock_vault = mock.Mock()

        self.service = GameService(
            swapper=self.mock_swapper,
            vault_service=self.mock_vault,
            config_path=self.config_path,
            manifest_dir=self.manifest_dir,
            cover_cache_dir=self.cover_cache_dir,
            failed_covers_path=self.failed_covers_path,
        )

    def tearDown(self):
        with self.service._lock:
            # Clear items to let workers exit if any are blocked
            while not self.service._cover_queue.empty():
                try:
                    self.service._cover_queue.get_nowait()
                    self.service._cover_queue.task_done()
                except queue.Empty:
                    break
        
        # Join any remaining threads
        for t in list(self.service._cover_workers):
            t.join(timeout=0.5)
            
        self.temp_dir.cleanup()

    def test_ensure_workers_started_respects_limit(self):
        # We put 5 items in the queue
        for i in range(5):
            self.service._cover_queue.put({
                "app_name": f"Game_{i}",
                "catalog_namespace": "ns",
                "catalog_item_id": f"id_{i}"
            })

        self.assertEqual(len(self.service._cover_workers), 0)

        block_event = threading.Event()
        
        def mock_loop():
            # Wait for event to keep the thread alive during assertion
            block_event.wait()

        with mock.patch.object(self.service, "_cover_worker_loop", side_effect=mock_loop):
            with self.service._lock:
                self.service._ensure_cover_workers_started_locked()
            
            # Since limit is 2, it should spawn exactly 2 threads
            self.assertEqual(len(self.service._cover_workers), 2)
            for t in self.service._cover_workers:
                self.assertTrue(t.is_alive())

        block_event.set()
        for t in self.service._cover_workers:
            t.join(timeout=1.0)

    def test_batch_writing_of_failed_covers(self):
        save_count = 0
        original_save = self.service._save_failed_covers_locked

        def mock_save():
            nonlocal save_count
            save_count += 1
            original_save()

        self.service._save_failed_covers_locked = mock_save

        game_1 = {
            "app_name": "Game_1",
            "catalog_namespace": "ns1",
            "catalog_item_id": "id1"
        }
        game_2 = {
            "app_name": "Game_2",
            "catalog_namespace": "ns2",
            "catalog_item_id": "id2"
        }

        def mock_process(task):
            time.sleep(0.02)
            with self.service._lock:
                self.service._mark_cover_fetch_failed_locked(
                    task["app_name"],
                    task["catalog_namespace"],
                    task["catalog_item_id"],
                    "test_failure"
                )

        with mock.patch.object(self.service, "_process_cover_task", side_effect=mock_process):
            with self.service._lock:
                self.service._enqueue_cover_fetch_locked(game_1)
                self.service._enqueue_cover_fetch_locked(game_2)

            # Wait for all tasks to be processed
            self.service._cover_queue.join()

            with self.service._lock:
                self.assertTrue("Game_1" in self.service._failed_covers)
                self.assertTrue("Game_2" in self.service._failed_covers)

            # Although 2 games failed, save_failed_covers_locked should have been called only ONCE
            # when the queue became completely empty!
            self.assertEqual(save_count, 1)
            self.assertTrue(self.failed_covers_path.exists())

    def test_worker_idle_timeout(self):
        game = {
            "app_name": "Game_1",
            "catalog_namespace": "ns1",
            "catalog_item_id": "id1"
        }

        with mock.patch.object(self.service, "_process_cover_task"):
            first_call = True
            original_get = self.service._cover_queue.get
            
            def mock_get(timeout=None):
                nonlocal first_call
                if first_call:
                    first_call = False
                    return original_get(timeout=timeout)
                else:
                    raise queue.Empty()

            self.service._cover_queue.get = mock_get

            with self.service._lock:
                self.service._enqueue_cover_fetch_locked(game)
            
            self.assertEqual(len(self.service._cover_workers), 1)
            worker = self.service._cover_workers[0]
            self.assertTrue(worker.is_alive())

            # Wait for worker thread to exit after queue.Empty is raised
            worker.join(timeout=2.0)
            self.assertFalse(worker.is_alive())
            self.assertEqual(len(self.service._cover_workers), 0)


if __name__ == "__main__":
    unittest.main()
