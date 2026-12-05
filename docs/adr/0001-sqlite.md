# ADR-001: Yerel depolama için SQLite

- **Durum:** Kabul edildi (2026-12-05)

## Bağlam

Platform yerel öncelikli, tek kullanıcılı bir araçtır. Workspace taşınabilir ve kolay yedeklenebilir olmalı; ek sunucu gerektirmemelidir.

## Karar

Her workspace için tek bir SQLite veritabanı (WAL, foreign_keys=ON, tek yazıcı) ve ham çıktılar için dosya sistemi. Erişim SQLAlchemy 2.x ile. Şema Alembic göçleriyle yönetilir (`aracim/storage/migrations`, ilk revizyon `0001`). Workspace açılırken veritabanı en güncel revizyona yükseltilir; mevcut bir veritabanı yükseltilmeden önce SQLite çevrimiçi yedekleme API'siyle `project.db.bak-<revizyon>-<zaman>` adıyla yedeklenir. Bilinmeyen (daha yeni) bir revizyondaki workspace açılmaz. Alembic öncesi `create_all` ile oluşturulmuş veritabanları `0001` olarak işaretlenir.

## Sonuçlar

(+) Sıfır kurulum, taşınabilirlik. (−) Çok kullanıcılı eşzamanlı erişim yok; paralel yazmalar sıralanmalı.

## Değerlendirilen alternatifler

PostgreSQL, DuckDB, düz JSON.
