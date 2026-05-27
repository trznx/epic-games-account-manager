# Frontend Style Layers

Bu klasördeki stil mimarisi tek merkezden yönetim için katmanlı tutulur.

Katman sırası:
- `tokens.css`: renk, font, spacing benzeri ortak değişkenler
- `base.css`: reset, global body, ortak scrollbar, seçim ve temel inheritance
- `layout.css`: shell, sidebar, main area gibi genel yerleşim
- `components.css`: buton, modal, menu, field, toggle, toolbar, empty state gibi tekrar kullanılabilir parçalar
- page dosyaları: yalnızca sayfaya özgü yerleşim ve varyasyonlar

Kurallar:
- Yeni global renk/font/radius/scrollbar tanımı page dosyalarına yazılmaz.
- Scrollbar değişikliği önce `tokens.css` ve `base.css` üzerinden yapılır.
- Yeni primitive gerekiyorsa `components.css` içine eklenir.
- Sadece tek bir sayfaya özgü stil gerekiyorsa ilgili page CSS dosyasına eklenir.
- Font ailesi için `--font-ui`, `--font-display`, `--font-mono` kullanılır.
