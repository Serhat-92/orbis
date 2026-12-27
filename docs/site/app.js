// orbis tanıtım sayfası — dil değiştirme, kopyalama, kaydırmada canlanma ve terminal oynatıcı.
// Dış bağımlılık yok, izleyici yok; her şey bu dosyada.
import { SESSION } from "./session.js";

const TR = {
  "nav.what": "orbis nedir?", "nav.how": "Nasıl çalışır", "nav.run": "Çalışırken gör",
  "nav.install": "Kurulum",
  "hero.tag": "Kapsam kontrollü · önizlemeli · kanıt bağlantılı keşif orkestrasyonu",
  "hero.say": "Güvenlik araçlarını tek yerden çalıştırın: izin verdiğiniz hedeflerin dışına çıkılmaz, " +
    "çalışacak komutu görmeden hiçbir şey başlamaz ve her sonuç geldiği dosyayı yanında taşır.",
  "hero.copy": "kopyala", "hero.copied": "kopyalandı", "hero.try": "2 dakikada dene",
  "hero.warn": "⚠ Yalnızca yetkili hedefler için: kendi sistemleriniz, yazılı izinli testler, laboratuvar ve CTF. " +
    "Kapsam yöneticisi bir korkuluktur; yasal izin belgesi değildir.",
  "what.h": "orbis nedir?",
  "what.p": "Bir sistemin güvenliğine bakmak çoğu zaman birkaç ayrı aracı — port tarayıcı, web tarayıcı, dizin " +
    "bulucu — tek tek çalıştırıp çıktılarını elle birleştirmek demektir. orbis bu araçları tek yerden çalıştırır: " +
    "yalnızca izin listenize eklediğiniz hedeflere dokunur, hiçbir şey çalışmadan önce çalışacak komutu gösterir ve " +
    "her sonucun geldiği dosyayı saklar. Amaç hız değil; sonradan her bulgunun nereden geldiğini söyleyebilmeniz ve " +
    "olmaması gereken yerde hiçbir şeyin çalışmamış olmasıdır.",
  "cmp.h1": "Araçları kendiniz çalıştırırken", "cmp.h2": "orbis ile",
  "cmp.a1": "Hedefin test etmeye izinli olduğunu kendiniz kontrol edersiniz",
  "cmp.b1": "İzin listenizde olmayan hedef reddedilir",
  "cmp.a2": "Her aracın parametrelerini ayrı ayrı bilmeniz gerekir",
  "cmp.b2": "Komut çalışmadan önce her parametre açıklanır",
  "cmp.a3": "Çıktıları kendiniz birleştirirsiniz",
  "cmp.b3": "Tek envanterde toplanır, her satır kanıtına bağlanır",
  "cmp.a4": "İki taramayı elle karşılaştırırsınız",
  "cmp.b4": "“bakıldı, yok” ile “bu kez bakılmadı” ayrı yazılır",
  "how.h": "4 adımda nasıl çalışır",
  "how.t1": "İzin ver", "how.p1": "Neye dokunulabileceğini yazarsınız. Gerisi reddedilir; yanlış yazdığınız bir adres de.",
  "how.t2": "Önizle", "how.p2": "orbis çalıştıracağı komutu ve her parametrenin ne yaptığını gösterir. Çalışan komut, gördüğünüzün birebir aynısıdır.",
  "how.t3": "Çalıştır", "how.p3": "Araç shell olmadan, zaman aşımı ve çıktı boyutu sınırıyla çalışır. Ham çıktısı saklanır.",
  "how.t4": "Kanıt", "how.p4": "Host, servis, endpoint ve bulgular bu çıktıdan türetilir; her biri geldiği dosyayı ve dosyadaki konumu taşır.",
  "run.h": "Çalışırken gör",
  "run.p": "Bu, yayımlanmış 1.0.0 ile yapılmış <b>gerçek bir oturumun kaydıdır</b>; hedef 127.0.0.1:8000 üzerindeki " +
    "yerel bir dinleyici. Çıktı geldiği gibi oynatılıyor, düzenlenmedi.",
  "run.title": "orbis 1.0.0 — gerçek bir çalıştırmanın kaydı · yalnızca 127.0.0.1",
  "run.pause": "duraklat", "run.play": "oynat", "run.restart": "baştan",
  "ev.h": "Her şey kanıtını taşır",
  "ev.p": "Terminal arayüzünde de raporda da her servis, endpoint ve bulgu; arkasındaki taramayı, ham dosyayı, " +
    "dosyadaki konumu ve maskelenmiş komutu söyler.",
  "ev.c1": "Terminal arayüzü: envanter ve her bilginin nereden geldiği.",
  "ev.c2": "HTML rapor: bir bulgunun kanıt dosyası, SHA-256'sı ve komutu. Raporlar v1.0.0'da Türkçedir.",
  "inst.h": "2 dakikada dene",
  "inst.p": "Docker yok, klonlama yok. orbis dış araçları paketlemez; Nmap'i kendi paket yöneticinizden kurun. " +
    "Sonra ikinci bir terminalde kendinize ait bir dinleyici başlatıp onu tarayın.",
  "inst.rest": "Kalan üç komut — port kuralı, tarama ve varlık ağacı — ne işe yaradıklarıyla birlikte README'de.",
  "inst.readme": "Tam iki dakikalık başlangıcı aç",
  "not.h": "orbis ne değil",
  "not.1": "<b>İstismar aracı değil.</b> İstismar modülü yoktur, hiçbir yere girmeye çalışmaz.",
  "not.2": "<b>Zafiyet tarayıcısı değil.</b> Kendi zafiyet imza veritabanını tutmaz.",
  "not.3": "<b>Otomatik “her şeyi tara” düğmesi değil.</b> Her aktif adım izin verdiğiniz bir hedef ve onayınız ister.",
  "not.4": "<b>İzin belgesi değil.</b> Kapsam yöneticisi kazaları önler; bir testi yasal hale getirmez.",
  "foot.docs": "Belgeler",
  "foot.note": "orbis yalnızca yetkili güvenlik testleri içindir. Yetkisiz tarama Türkiye'de TCK md. 243–245 " +
    "kapsamında suçtur. Bu sayfada izleyici yoktur ve üçüncü taraftan hiçbir şey yüklenmez.",
};

const EN = {};
document.querySelectorAll("[data-i18n]").forEach((el) => { EN[el.dataset.i18n] = el.innerHTML; });
EN["hero.copy"] = "copy"; EN["hero.copied"] = "copied";
EN["run.pause"] = "pause"; EN["run.play"] = "play"; EN["run.restart"] = "restart";

const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
let lang = "en";

function t(key) { return (lang === "tr" ? TR[key] : EN[key]) ?? EN[key] ?? ""; }

function applyLang(next) {
  lang = next;
  document.documentElement.lang = next;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const v = (next === "tr" ? TR : EN)[el.dataset.i18n];
    if (v !== undefined) el.innerHTML = v;
  });
  document.querySelectorAll(".lang button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.lang === next));
  });
  // Dar ekranda tablo karta dönüşür; başlıklar hücrelerin üstüne etiket olarak yazılır.
  const heads = [...document.querySelectorAll(".cmp th")].map((th) => th.textContent.trim());
  document.querySelectorAll(".cmp tbody tr").forEach((tr) => {
    [...tr.children].forEach((td, i) => td.setAttribute("data-h", heads[i] ?? ""));
  });
  try { localStorage.setItem("orbis-lang", next); } catch (e) { /* özel pencere */ }
  player.restart();
}

document.querySelectorAll(".lang button").forEach((b) => {
  b.addEventListener("click", () => applyLang(b.dataset.lang));
});

// ------------------------------------------------------------------ kopyala
document.querySelectorAll(".copy").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const text = btn.parentElement.querySelector("code").textContent;
    try {
      await navigator.clipboard.writeText(text);
    } catch (e) {
      const r = document.createRange();
      r.selectNodeContents(btn.parentElement.querySelector("code"));
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    }
    btn.textContent = t("hero.copied");
    btn.dataset.done = "1";
    setTimeout(() => { btn.textContent = t("hero.copy"); btn.dataset.done = ""; }, 1600);
  });
});

// ------------------------------------------------------- kaydırdıkça canlanma
const steps = document.querySelectorAll(".step");
if (reduced || !("IntersectionObserver" in window)) {
  steps.forEach((s) => s.classList.add("in"));
} else {
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
  }, { threshold: 0.25 });
  steps.forEach((s) => io.observe(s));
  // Güvenlik ağı: gözlemci hiç tetiklenmezse (ör. yazdırma, ekran görüntüsü) kartlar yine görünür.
  setTimeout(() => steps.forEach((s) => s.classList.add("in")), 1200);
}

// ------------------------------------------------------------ terminal kaydı
const player = {
  body: document.getElementById("term"),
  cap: document.getElementById("term-cap"),
  toggle: document.getElementById("term-toggle"),
  timer: null,
  running: false,

  html(parts) {
    return parts.map(([text, cls]) => {
      const esc = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
      return cls ? `<span class="${cls}">${esc}</span>` : esc;
    }).join("");
  },

  frames() {
    // Her kare: ekranın o anki hali. Kayıt birebir; yalnızca gösterim hızı bizim.
    const scenes = SESSION[lang];
    const out = [];
    let screen = [];
    for (const sc of scenes) {
      if (sc.clear) screen = [];
      const prompt = '<span class="prompt">$ </span>';
      for (let i = 0; i <= sc.cmd.length; i += 3) {
        const typed = sc.cmd.slice(0, i).replace(/&/g, "&amp;").replace(/</g, "&lt;");
        out.push({ lines: screen.concat([prompt + typed + '<span class="caret"></span>']),
                   cap: sc.caption, ms: 42 });
      }
      screen = screen.concat([prompt + sc.cmd.replace(/&/g, "&amp;").replace(/</g, "&lt;")]);
      out.push({ lines: screen.slice(), cap: sc.caption, ms: 380 });
      for (let i = 0; i < sc.out.length; i += 3) {
        screen = screen.concat(sc.out.slice(i, i + 3).map((p) => this.html(p)));
        out.push({ lines: screen.slice(), cap: sc.caption, ms: 70 });
      }
      out.push({ lines: screen.slice(), cap: sc.caption, ms: 2400 });
      screen = screen.concat([""]);
    }
    return out;
  },

  paint(frame) {
    this.body.innerHTML = frame.lines.join("\n");
    this.cap.textContent = frame.cap;
    this.body.scrollTop = this.body.scrollHeight;
  },

  step() {
    if (this.i >= this.all.length) { this.i = 0; }
    const f = this.all[this.i++];
    this.paint(f);
    this.timer = setTimeout(() => this.step(), f.ms);
  },

  start() {
    this.stop();
    this.running = true;
    this.toggle.textContent = t("run.pause");
    this.step();
  },

  stop() {
    clearTimeout(this.timer);
    this.running = false;
    this.toggle.textContent = t("run.play");
  },

  restart() {
    this.all = this.frames();
    this.i = 0;
    if (reduced) { this.stop(); this.paint(this.all[this.all.length - 1]); return; }
    this.start();
  },
};

player.toggle.addEventListener("click", () => (player.running ? player.stop() : player.start()));
document.getElementById("term-restart").addEventListener("click", () => player.restart());

let saved = null;
try { saved = localStorage.getItem("orbis-lang"); } catch (e) { /* yok sayılır */ }
applyLang(saved === "tr" || (!saved && (navigator.language || "").startsWith("tr")) ? "tr" : "en");
