-- Semantic Galaxy: Supabase şeması (PLAN_ETKILESIM P2.1 + PLAN_MOBIL Bölüm 3).
-- Supabase panelinde SQL Editor'a yapıştırıp bir kez çalıştırılır. Tekrar çalıştırmak zararsızdır.

create table if not exists bookmarks (
  id bigint generated always as identity primary key,
  baslik text not null default '',
  link text not null default '',
  aciklama text not null default '',
  tags text not null default 'genel',
  kaynak text not null default 'web',
  gorsel text not null default '',
  kullanici_notu text not null default '',
  kanal text not null default 'streamlit',
  durum text not null default 'hazir'
    check (durum in ('bekliyor', 'hazir', 'hata', 'arsiv')),
  hata_mesaji text not null default '',
  gosterim_sayisi int not null default 0,
  son_gosterim timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Mobil kanallar dahil izinli kaynaklar
alter table bookmarks drop constraint if exists bookmarks_kanal_check;
alter table bookmarks add constraint bookmarks_kanal_check
  check (kanal in ('streamlit', 'telegram', 'mobil', 'mobil_paylas',
                   'import_csv', 'import_instagram', 'import_tarayici'));

-- Kategori: koleksiyondan, otomatik ya da elle (src/categories.py). Boş = kategorisi yok.
alter table bookmarks add column if not exists kategori text not null default '';
alter table bookmarks add column if not exists kategori_kaynak text not null default '';

-- Aynı link iki kez kaydedilemez (boş link hariç: linksiz notlar serbest)
create unique index if not exists bookmarks_link_uniq on bookmarks (link) where link <> '';
create index if not exists bookmarks_durum_idx on bookmarks (durum);

-- Bilinçli olarak HİÇ policy yok: anon/public anahtarla hiçbir şey okunamaz/yazılamaz.
-- Mobil API (sunucu tarafı) service_role anahtarı kullanır; bu anahtar uygulamaya ve repoya girmez.
alter table bookmarks enable row level security;

-- Not: v1 API embedding'leri ve 3B koordinatları VPS'teki /data önbelleğinde tutar.
-- pgvector kolonları (embedding vector(384), x/y/z) ileride sunucu tarafı arama gerekirse eklenir.
