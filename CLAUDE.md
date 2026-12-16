# FairConsult M2C Agents — Meter-to-Cash için agentic AI

Ekip ortak dosyası. Repo sahibi: Umut. Kapsam kararları Oktay'ın onayına bağlıdır.

## Proje dokümanı (blueprint)

`docs/BLUEPRINT.md` projenin blueprint'idir: kapsam, agent'lar, iş kuralları, veri modeli, mimari ve kararlar.
Bir kural, eşik ya da karar lazım olduğunda önce onu oku.

Projede yapılan **her** değişiklikte (iş kuralı, veri, mimari, ekran, karar), aynı iş içinde:
1. `docs/BLUEPRINT.md`'ye işle ve §10 Değişiklik günlüğüne bir satır ekle.
2. Blueprint değişikliğini kodla aynı commit'e koy.

Kararlar proje sahibinindir. Blueprint'te olmayan bir yaklaşım kararı gerekirse seçenekleri
tradeoff'larıyla sun, tek başına seçme.

**Blueprint de yanlış olabilir.** Bir kural, eşik ya da veri seçimi süreç mantığına aykırı görünürse
kendin düzeltme; kullanıcıya sade Türkçe, tek soru tek konu, önerdiğin seçenek ilk sırada sor.
Cevap gelince blueprint'e karar olarak işle.

## Değişmez ilkeler

- **Salt okuma:** SAP'ye ve hiçbir dış sisteme yazılmaz; yalnız POC'nin karar kaydı (`data/runtime.db`).
- **İnsan karar verir:** agent önerir; uzman onaylar, düzenler ya da reddeder.
- **Hesabı kod yapar, LLM yalnız konuşur:** kurallar test edilebilir fonksiyonlardır; LLM gerekçe
  cümlesi yazar ve soruları agent araçlarıyla cevaplar.
- **Her bulgu kaynağını taşır:** kural ID'si ve kaynak kayıt ID'leri.
- **Belirsizlik açıkça söylenir:** eksik veride tahmin yok; gri "veri eksik" durumu.
- **Sentetik veri:** gerçek müşteri (SCE) verisi kullanılmaz. IS-U BPEM projesinin müşteri verisi ve
  Alman piyasasına özgü içeriği (MaLo/MeLo, APE vb.) buraya girmez.
- **SAP'nin standart agent'larıyla yarışılmaz:** okuma, faturalama, fatura kesme ve tarife
  SAP'nin planında; ilk faz Orkestratör, Ana Veri, Cihaz ve Tahsilat agent'larıdır.

## Kaynak dosyalar

- `ontology/m2c_ontology.ttl` — verinin ve kuralların ortak anlamı (OWL + SHACL). Yeni kural veya
  veri alanı önce buraya, sonra koda; koddaki her `rule_id` burada `m2c:ruleId` olarak bulunmalı
  (test kontrol eder).
- `scripts/generate_data.py` — sentetik veri üreticisi; çıktı `data/m2c.db`. Her kuralı tetikleyen
  kopuklar veriye bilerek konur ve `data/planted_findings.json`'da listelenir.
- `docs/BLUEPRINT.md` — blueprint.

## Komutlar

- Kurulum: `uv sync`
- Testler: `uv run pytest`
- Veri üretimi: `uv run python scripts/generate_data.py`

## Git'i Claude yönetir

Ekip arkadaşları git bilmeyebilir; git ve GitHub işlerini **sen yürütürsün**, kullanıcıya terim değil
sonuç anlatırsın. **Main'e alma tek istisnadır:** her zaman kullanıcıya sor, yalnız "main'e al"
(ya da açıkça evet) derse birleştir.

- Oturum başında `git fetch origin`; `main` üzerindeysen önce `git pull`, sonra
  `feat/<kisa-konu>` dalı aç ve kullanıcıya tek cümleyle söyle.
- Dal `origin/main`'in gerisindeyse `origin/main`'i dala merge et.
- Her anlamlı adımda commit (mesaj İngilizce, kısa) ve push.
- İş bitince: testler yeşil, blueprint güncel, PR açık; sonra "main'e alayım mı?" diye sor.

**Hard guardrail:** `main`'e doğrudan commit veya push, force push, `git reset --hard`, başkasının
dalını silme, `.env` commit'leme yapılmaz. LLM key'i yalnız `.env`'de durur; koda, loga, commit'e
yazılmaz.
