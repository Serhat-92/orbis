# Contributing

Türkçe: [aşağıda](#katkı-rehberi)

1. Open an issue, or take an existing one.
2. Create a branch; keep the change small and focused.
3. `ruff check . && ruff format --check . && mypy && pytest` must pass.
4. A new parser needs fixtures and golden files (`tests/fixtures`, `tests/golden`).
5. In fixtures, use documentation ranges instead of real IPs and domain names
   (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `example.com`).
6. New external process calls go only through `orbis.execution` (ADR-003).
7. Architecture decisions are recorded as ADRs under `docs/adr/`.
8. Commits follow [Conventional Commits](https://www.conventionalcommits.org/) and carry a DCO
   sign-off: `git commit -s` (the `dco` job in CI checks every commit in a PR; bot commits are
   exempt). Fill in the security checklist in the PR template.
9. Do not edit `CHANGELOG.md`. Add a fragment `changelog.d/<PR number or short name>.<type>.md`
   instead (types: `breaking`, `security`, `added`, `changed`, `fixed`, `docs`; see
   [changelog.d/README.md](changelog.d/README.md)). CI stops a PR without one; Dependabot PRs
   are exempt.
10. A change that is visible from outside (exit codes, the CLI contract, the workspace schema,
   the plugin API) is marked as **breaking** in the PR and in a `breaking` fragment (the
   marker is the Turkish word **KIRICI**; see [stability.md](docs/en/stability.md)).

## Contributions we do not accept

orbis is a **reconnaissance and orchestration** tool for authorized testing. These are not
accepted, also not as plugins:

- exploit modules, or flows that exploit a vulnerability automatically;
- generating payloads, shellcode or malware;
- persistence, remote control (C2), lateral movement or credential harvesting features;
- changes meant to bypass the scope check, approval or security warnings;
- detection or trace evasion (log deletion, EDR/IDS evasion).

If a tool adapter calls a tool that can do such things, the flags that enable them must be
forbidden in the manifest (`forbidden_raw_flags`), and the risk level must be declared honestly.

## Issues and PRs that ask for misuse

Issues, discussions or PRs that ask for help scanning or exploiting a system without
authorization, or bypassing a protection, are closed with this answer and locked if needed:

> orbis is only for your own systems, tests with written permission, labs and CTFs. This
> request is out of scope and is being closed (README "Responsible use", CODE_OF_CONDUCT.md).

Repeated cases are handled under the enforcement guidelines of the code of conduct. A suspected
security vulnerability is never discussed in a public issue: see [SECURITY.md](SECURITY.md).

## Plugin contributions

New tool adapters do not go into the orbis repository; they come as **separate packages**,
written with `orbis.sdk` without touching the core source code.

- Start here: [plugin guide](docs/en/plugin-guide/README.md); template: `templates/plugin/`.
- In the package repository, `orbis plugin test . --verified` and `pytest` must pass.
- For the `verified` level: [acceptance criteria and how to apply](docs/en/plugin-guide/10-verified.md);
  apply with the "Plugin verified başvurusu" issue template.
- If something is missing in `orbis.sdk` (for example a new helper), open an issue first: the
  SDK surface is protected by `plugin_api` and grows only for real needs.

---

# Katkı Rehberi

1. Bir issue açın veya mevcut bir issue'yu üstlenin.
2. Dal açın, değişikliği küçük ve odaklı tutun.
3. `ruff check . && ruff format --check . && mypy && pytest` yeşil olmalı.
4. Yeni parser → fixture + golden dosya zorunlu (`tests/fixtures`, `tests/golden`).
5. Fixture'larda gerçek IP/alan adı yerine belgeleme aralıkları kullanın
   (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `example.com`).
6. Yeni dış süreç çağrısı yalnızca `orbis.execution` üzerinden yapılır (ADR-003).
7. Mimari kararlar `docs/adr/` altında ADR olarak kaydedilir.
8. Commit'ler [Conventional Commits](https://www.conventionalcommits.org/) biçiminde ve DCO
   imzalı olmalı: `git commit -s` (CI'daki `dco` işi PR'daki her commit'i denetler; bot
   commit'leri muaf). PR şablonundaki güvenlik kontrol listesini doldurun.
9. `CHANGELOG.md`'yi düzenlemeyin. Onun yerine `changelog.d/<PR-no ya da kısa-ad>.<tür>.md`
   parçası ekleyin (türler: `breaking`, `security`, `added`, `changed`, `fixed`, `docs`;
   bkz. [changelog.d/README.md](changelog.d/README.md)). Parçasız PR'ı CI durdurur; Dependabot
   PR'ları muaf.
10. Çıkış kodu, CLI sözleşmesi, workspace şeması veya plugin API'si gibi dışarıdan görünen
   bir değişiklik PR'da ve bir `breaking` parçasında **KIRICI** olarak işaretlenir.

## Kabul edilmeyen katkılar

orbis yetkili testler için bir **keşif ve orkestrasyon** aracıdır. Aşağıdakiler, plugin olarak
da dahil, kabul edilmez:

- istismar (exploit) modülleri veya bir zafiyeti otomatik olarak sömüren akışlar;
- payload, shellcode veya zararlı yazılım üretimi;
- kalıcılık (persistence), uzaktan kontrol (C2), yanal hareket veya kimlik bilgisi toplama
  özellikleri;
- kapsam denetimini, onayı veya güvenlik uyarılarını atlatmaya yönelik değişiklikler;
- tespit/iz atlatma (log silme, EDR/IDS atlatma) özellikleri.

Bir araç adaptörü bu tür işler yapabilen bir aracı çağırıyorsa, o yetenekleri açan bayraklar
manifestte yasaklanmalı (`forbidden_raw_flags`) ve risk düzeyi dürüstçe beyan edilmelidir.

## Kötüye kullanım içeren issue ve PR'lar

Yetkisiz bir sisteme tarama, istismar ya da bir korumayı atlatma için yardım isteyen issue'lar,
tartışmalar veya PR'lar şu yanıtla kapatılır ve gerekirse kilitlenir:

> orbis yalnızca kendi sistemleriniz, yazılı izinli testler, laboratuvar ve CTF ortamları
> içindir. Bu istek kapsam dışında olduğu için kapatılıyor (README "Sorumlu kullanım",
> CODE_OF_CONDUCT.md).

Tekrarlayan durumlar davranış kurallarının uygulama yönergelerine göre ele alınır. Bir
güvenlik açığı şüphesi ise asla herkese açık issue'da tartışılmaz: [SECURITY.md](SECURITY.md).

## Plugin katkıları

Yeni araç adaptörleri orbis deposuna değil, **ayrı paketler** olarak gelir: çekirdek kaynak
koduna dokunmadan `orbis.sdk` ile yazılır.

- Başlangıç: [docs/plugin-guide](docs/plugin-guide/README.md); şablon: `templates/plugin/`.
- Paket deposunda `orbis plugin test . --verified` ve `pytest` yeşil olmalı.
- `verified` seviyesi için [kabul kriterleri ve başvuru akışı](docs/plugin-guide/10-verified.md);
  başvuru "Plugin verified başvurusu" issue şablonuyla yapılır.
- `orbis.sdk`'da eksik bir şey varsa (ör. yeni bir yardımcı), önce bir issue açın: SDK yüzeyi
  `plugin_api` ile korunur ve yalnızca gerçek ihtiyaçla genişler.
