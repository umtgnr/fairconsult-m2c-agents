# FairConsult M2C Agents — Blueprint

Sürüm 0.1 · 2026-12-16 · Kaynak: "Meter-to-cash için agentic AI: konsept notu"

## 1. Amaç ve kapsam

Meter-to-cash (M2C) sürecini adımlara böler, her adıma bir uzman agent ve hepsinin üstüne bir
orkestratör koyarız. İlk fazda SAP'nin kendi agent planıyla çakışmayan dört agent vardır:
**M2C Orkestratör**, **Ana Veri Agent'ı**, **Cihaz Agent'ı** ve **Tahsilat Agent'ı**.

Seçim ölçütleri: işin hacmi, bugün elle harcanan emek, kuralların netliği ve SAP'nin aynı işe agent
planlayıp planlamadığı.

Kapsam dışı (ilk faz): okuma istisnası, faturalama belgesi, fatura kesme ve tarife agent'ları
(SAP'nin planında). Saha iş emri planlaması ve ekip ataması da bu projenin kapsamı dışındadır.

## 2. Süreç ve SAP'nin planı

M2C beş adımdır: cihaz yönetimi → sayaç okuma → faturalama → fatura kesme → tahsilat.
SAP, makul olmayan okuma, faturalama belgesi, takılan fatura belgesi ve tarife için dört agent
planlıyor (ASUG, 2026). Biz iki ucu (cihaz, tahsilat), bütün adımların altındaki ana veriyi ve
bunları birleştiren orkestratörü alırız.

## 3. Agent'lar

| Ajan | Kod | Neyi yakalar | Faz |
|---|---|---|---|
| M2C Orkestratör | O | Vakayı adımlar boyunca izler; istisnanın kökünü önceki adımda arar; tek öneri üretir | 1 |
| Ana Veri Agent'ı | M | İş ortağı, tesisat, cihaz, sözleşme zincirindeki kopuklar | 1 |
| Cihaz Agent'ı | D | İşlenmemiş ya da hatalı sayaç değişimi, eksik okuma, sertifika | 1 |
| Tahsilat Agent'ı | C | İhtar, ödeme planı, kesme önerisi; eşleşmeyen ödeme; alacak bakiyesi | 1 |
| Okuma Agent'ı | — | Makul olmayan okuma | 2, SAP'ninki yoksa |
| Faturalama Agent'ı | — | Faturası kesilemeyen belge | 2, SAP'ninki yoksa |

Her agent bulgu üretir: `rule_id`, durum (yeşil / sarı / kırmızı / gri), metin, girdiler ve kaynak
kayıt ID'leri. Vakanın durumu en ağır bulgudur (O4).

## 4. İş kuralları

Kural kimlikleri ve eşikler başlangıç önerisidir; pilotta müşteri verisiyle ayarlanır. Eşikler kodda
parametredir.

### 4.1 Orkestratör (O)

| Kural | Ne zaman çalışır | Sonuç |
|---|---|---|
| O1 Kök arama | Bir adımda istisna var | Zincirde geriye bakar: tahsilat → fatura kesme → faturalama → okuma → cihaz → ana veri |
| O2 Engelleyici bulgu | Önceki adımda açık bir bulgu var | Sonraki adımın önerisi durur; önce kök düzeltilir |
| O3 Veri eksik | Bir adımın verisi yok ya da geçmiş 3 kayıttan az | Gri "veri eksik"; tahmin yapılmaz |
| O4 Durum birleştirme | Birden fazla bulgu var | Vakanın durumu en ağır bulgudur |
| O5 İnsan kararı | Her öneri | Onay, düzenleme ya da ret; karar kaydedilir, SAP'ye yazılmaz |

### 4.2 Ana Veri Agent'ı (M)

| Kural | Ne zaman çalışır | Sonuç |
|---|---|---|
| M1 Cihazsız tesisat | Aktif sözleşmesi olan bir tesisatta takılı sayaç yok | Bulgu: faturalanamaz tesisat |
| M2 Sözleşmesiz tüketim | Sözleşmesi olmayan bir tesisatta okuma ya da tüketim var | Bulgu: faturasız tüketim |
| M3 Mükerrer iş ortağı | İsim, adres ve kimlik bilgisi çok benzeyen iki iş ortağı | Öneri: birleştirme incelemesi (birleştirmeyi insan yapar) |
| M4 Adres uyumsuzluğu | Tesisatın adresi bağlı olduğu tesis adresinden farklı | Bulgu: yanlış adres |
| M5 Tarife sınıfı | Tesisatın tarife sınıfı müşteri tipine uymuyor | Bulgu: yanlış tarife |
| M6 Eksik hesap ayarı | Cari hesapta ihtar prosedürü ya da ödeme koşulu boş | Bulgu: tahsilat adımları çalışmaz |

Durumlar: M1 ve M2 kırmızıdır (fatura kesilmeyen tüketim, doğrudan gelir kaybı); M3–M6 sarıdır
(düzeltilmesi gereken veri). M3 yalnız aynı adres ve aynı kimlik numarasına sahip iş ortaklarını
karşılaştırır; isim benzerliği eşiği 0,9'dur. M5'te konut müşterisi `R-`, ticari müşteri `C-`
ile başlayan tarife sınıfında olmalıdır. Kod: `m2c/agents/master_data.py`.

### 4.3 Cihaz Agent'ı (D)

| Kural | Ne zaman çalışır | Sonuç |
|---|---|---|
| D1 İşlenmemiş değişim | Sayaç değişimi servis emri kapanmış, cihaz geçmişinde değişim yok | Bulgu |
| D2 Seri numarası | Servis emrindeki seri numarası cihaz kaydındakiyle aynı değil | Bulgu |
| D3 Tarih | Servis emri ile cihaz geçmişindeki değişim tarihi arasında 1 günden fazla fark | Bulgu |
| D4 Açıklanan sıçrama | Okumadaki sıçrama aynı dönemdeki bir cihaz değişimiyle çakışıyor | Not |
| D5 Son okuma eksik | Sökülen sayacın son okuması yok | Bulgu |
| D6 İlk okuma eksik | Takılan sayacın ilk okuması yok | Bulgu |
| D7 Numaratör uyumu | Takılan sayacın numaratör yapısı tesisatın tarifesiyle uyuşmuyor | Bulgu |
| D8 Sertifika süresi | Kalibrasyon sertifikası 90 gün içinde doluyor ya da dolmuş | Öneri: periyodik değişim |
| D9 Geciken değişim | Açık değişim emri planlanan tarihi geçti ve tesisat tahmini okumayla faturalanıyor | Öneri: öncelik artır |
| D10 Tekrarlayan değişim | Aynı tesisatta 12 ayda 2 ya da daha fazla değişim | Bulgu: kök neden incelemesi |

Durumlar: D1, D5 ve D6 kırmızıdır (fatura yanlış sayaçla ya da başlangıç/bitiş değeri olmadan
kesilir); D2, D3, D7, D8, D9 ve D10 sarıdır; D4 yeşil bir nottur (sıçrama cihaz değişimiyle
açıklanıyor, ekranda "Note"). Bir servis emri, kurulumdan sonraki ilk takılmadan itibaren 30 gün
içindeki cihaz geçmişi satırıyla eşleştirilir (D1–D3). D4, faturalanan aylık tüketimin önceki
ayların medyanının en az 2,5 katı olduğu ve aynı ay ya da bir önceki ay içinde cihaz değişimi
bulunan durumdur; cihaz değişimi olmayan sıçramalar SAP'nin okuma agent'ının alanıdır.
Kod: `m2c/agents/device.py`.

### 4.4 Tahsilat Agent'ı (C)

| Kural | Ne zaman çalışır | Sonuç |
|---|---|---|
| C1 Sonraki adım | Vadesi geçmiş bakiye ve mevcut ihtar seviyesi | Öneri: ödeme planı, ihtar ya da kesme |
| C2 Korunan müşteri | Hesapta kesmeyi kısıtlayan bir işaret var | Kesme önerilmez; insana gider |
| C3 Kesme talebi | Kesme önerisi onaylandı | Kesme servis emri taslağı |
| C4 Ödeme geldi | Açık kesme talebi varken ödeme kaydedildi | Öneri: iptal ya da yeniden bağlama |
| C5 Ödeme sözü | Geçerli bir ödeme planı ya da söz var | İhtar ve kesme önerilmez |
| C6 Açık itiraz | Faturaya müşteri itirazı açık | İtiraz edilen tutar tahsilattan çıkarılır |
| C7 Şüpheli borç | Borç tahmini okumaya dayalı faturadan ve aynı tesisatta açık bir D ya da M bulgusu var | Kesme önerilmez; önce fatura düzeltilir |
| C8 Asgari tutar | Vadesi geçmiş tutar eşik altında (öneri: 50 $) | Yalnız hatırlatma |
| C9 Kesme günü | Kesme günü hafta sonu, tatil öncesi ya da sıcak hava kısıtı | Uygun ilk gün önerilir |
| C10 Kesme süresi | Onaylı kesme talebi süresinde yapılmadı (öneri: 5 iş günü) | Uyarı |
| C11 Yeniden bağlama süresi | Ödeme sonrası yeniden bağlama süresinde yapılmadı (öneri: 24 saat) | En yüksek öncelik |
| C12 Eşleşmeyen ödeme | Gelen ödeme hiçbir cari hesaba eşleşmedi | Aday hesaplar, güven puanıyla |
| C13 Alacak bakiyesi | Kapanmış bir hesapta alacak bakiyesi var | Öneri: iade, mahsup ya da silme |

C2, C8, C9, C10 ve C11'deki kısıtlar düzenlemeye bağlıdır; müşteri için geçerli olanlar pilotta netleşir.

## 5. Veri modeli

Sentetik veri `scripts/generate_data.py` ile üretilir, `data/m2c.db` (SQLite) dosyasına yazılır.
Tablo ve alan adları S/4HANA Utilities nesnelerine karşılık gelir; gerçek tablo yapısı pilotta
doğrulanır.

| Tablo | Karşılığı (örnek) | İçerik |
|---|---|---|
| `business_partner` | BUT000 | İsim, adres, kimlik, müşteri tipi, korunan müşteri işareti |
| `premise` | EVBS | Tesis adresi |
| `installation` | EANL | Tesis, tarife sınıfı |
| `contract` | EVER | Tesisat, iş ortağı, cari hesap, başlangıç, bitiş |
| `device` | EQUI | Seri numarası, numaratör yapısı, sertifika bitişi |
| `device_history` | EGERH | Tesisat, cihaz, takılma ve sökülme tarihi |
| `service_order` | Servis emri | Tür (değişim, kesme, yeniden bağlama), tarih, durum, seri numarası |
| `meter_read` | EABL | Tarih, değer, neden, tahmini mi |
| `billing_doc` | ERCH | Dönem, tutar, durum, tahmini mi |
| `contract_account` | FKKVKP | İhtar prosedürü, ödeme koşulu |
| `open_item` | DFKKOP | Tutar, vade, kalan |
| `payment` | — | Tutar, tarih, gönderen, eşleşen hesap |
| `dunning` | FKKMAKO | Seviye, tarih |

Üretici, kuralları tetikleyen kopukları bilerek koyar ve `data/planted_findings.json`'a yazar:
her kayıt `rule_id` ve kaynak kayıt ID'lerini taşır. Agent testleri bu listeyi beklenen sonuç
olarak kullanır: her ekili vaka bulunmalıdır. Temiz müşterilerde de doğal gecikmiş ödemeler olur; bu yüzden C1 gibi
kurallar ekili vakadan fazlasını bulabilir.

Varsayılan: 200 iş ortağı, tohum 7, veri tarihi 2026-12-08, 12 aylık okuma ve fatura. 28 ekili vaka:
M1–M6, D1–D10, C1–C2 ve C4–C13. O kuralları orkestrasyon, C3 iş akışı adımı olduğu için veri vakası yoktur.

## 6. Mimari

- Ontoloji (OWL + SHACL) — `ontology/m2c_ontology.ttl`: kavramlar, ilişkiler, kurallar ve kural
  kimlikleri. Ana Veri kurallarının çoğu SHACL şekli olarak da yazılır.
- Kural motoru (Python): her agent saf fonksiyonlardan oluşur; aynı girdiye aynı çıktıyı verir.
  Bulgu yapısı `m2c/findings.py`; ajanlar `m2c/agents/`; `scripts/run_agents.py` bütün ajanları
  çalıştırıp bulguları okunur bir rapor ve `data/findings.json` olarak verir.
- API (FastAPI, `m2c/api.py`, port 8010): `/api/summary`, `/api/findings`, `/api/rules` (ontolojiden),
  `/api/records/{tür}/{id}` (kayıt ve bağlı kayıtlar), `/api/decisions` (karar kaydı, `data/runtime.db`).
- Ekran (`web/`, React + UI5 Web Components / Fiori, port 5190): Findings sayfası. Üstte özet kutucuklar
  (kritik, inceleme, karar verilen, agent'lar), durum ve agent filtresi, bulgu tablosu. Bir bulguya
  tıklanınca sağda ayrıntı paneli açılır: kuralın ontolojideki açıklaması, kuralın karşılaştırdığı
  değerler, kaynak kayıtlar (bağlı kayıtlara tıklanarak açılır, son okumalar), not ve Onayla / Reddet.
  Karar yalnız POC'nin kaydına yazılır; Geri al ile kaldırılır. Ekran dili İngilizce (müşteri demosu).
- `Demo-Baslat.bat` her şeyi kurar ve açar. Portlar Asset Ops demosundan (8000/5180) farklıdır, ikisi
  aynı anda çalışabilir.
- Knowledge graph: vaka → hesap, tesisat, cihaz, okuma, belge; bulgu → kural → kaynak kayıt.
- Joule benzeri sohbet katmanı: LLM agent araçlarını çağırır; cevaptaki her rakam araç çıktısıyla
  karşılaştırılır.
- Hedef platform: SAP BTP (Cloud Foundry, App Router, XSUAA), LLM için SAP AI Core.

## 7. Ontoloji

Namespace `https://fairconsult.example/m2c#` (önek `m2c:`). Sınıflar: `BusinessPartner`, `Premise`,
`Installation`, `Contract`, `Device`, `Register`, `DeviceInstallation`, `ServiceOrder`, `MeterRead`,
`BillingDocument`, `ContractAccount`, `OpenItem`, `Payment`, `DunningNotice`, `PaymentPromise`,
`Dispute`; agent katmanı `Agent`, `BusinessRule`, `Finding`, `Decision`.
Her kural `m2c:BusinessRule` olarak `m2c:ruleId`, etiket, açıklama ve sahibi agent ile tanımlıdır.

## 8. Riskler

| Risk | Önlem |
|---|---|
| SAP'nin standart agent'larıyla çakışma | Okuma, faturalama ve fatura kesmeye girilmez |
| Kesme kuralları düzenlemeye bağlı | C2 ve C7 her zaman insana gider; kurallar müşteriyle netleşir |
| M3'te yanlış eşleşme | Yalnız inceleme önerilir; birleştirmeyi insan yapar |
| Sentetik verinin gerçekçiliği | Yapı S/4HANA Utilities'e göre kurulur |
| Kapsamın büyümesi | İlk faz dört agent ile sınırlı |

## 9. Açık kararlar

- İlk faz kapsamı: Orkestratör, Ana Veri, Cihaz, Tahsilat (Oktay onayı bekleniyor)
- Sentetik veri setinin büyüklüğü ve senaryoları

## 10. Değişiklik günlüğü

| Tarih | Değişiklik |
|---|---|
| 2026-12-16 | v0.1: Repo açıldı. Blueprint konsept notundan oluşturuldu; ontoloji iskeleti (O1–O5, M1–M6, D1–D10, C1–C13) ve sentetik veri üreticisinin ilk hali eklendi. |
| 2026-12-16 | Ana Veri Agent'ı (M1–M6) ve bulgu raporu eklendi; ekili 6 ana veri vakasının hepsini kaynak kayıtlarıyla buluyor. Üreticide C13 vakasının sözleşme bitişinden sonraki okumaları kaldırıldı (M2'yi yanlışlıkla tetikliyordu). |
| 2026-12-16 | Karar (Umut): kendi web ekranımız. Findings ekranı, API ve `Demo-Baslat.bat` eklendi; karar kaydı `data/runtime.db`'de. |
| 2026-12-16 | Cihaz Agent'ı (D1–D10) eklendi; ekili 10 cihaz vakasının hepsini kaynak kayıtlarıyla buluyor. Ekranda Cihaz Agent'ı canlı; servis emri kayıtları ayrıntı panelinde açılıyor. |
