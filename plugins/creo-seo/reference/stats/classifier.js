// GENERATED from channel-ruleset.json version 1.1.0. Do not edit.
export const RULESET_VERSION = "1.1.0";
const SEARCH = new Set([
  "search.aol.com", "ask.com", "baidu.com", "m.baidu.com", "bing.com", "cn.bing.com", "search.brave.com", "coccoc.com", "daum.net", "dogpile.com",
  "duckduckgo.com", "ecosia.org", "google.ad", "google.ae", "google.al", "google.am", "google.as", "google.at", "google.az", "google.ba", "google.be",
  "google.bf", "google.bg", "google.bi", "google.bj", "google.bs", "google.bt", "google.by", "google.ca", "google.cat", "google.cd", "google.cf",
  "google.cg", "google.ch", "google.ci", "google.cl", "google.cm", "google.cn", "google.co.ao", "google.co.bw", "google.co.ck", "google.co.cr",
  "google.co.id", "google.co.il", "google.co.in", "google.co.jp", "google.co.ke", "google.co.kr", "google.co.ls", "google.co.ma", "google.co.mz",
  "google.co.nz", "google.co.th", "google.co.tz", "google.co.ug", "google.co.uk", "google.co.uz", "google.co.ve", "google.co.vi", "google.co.za",
  "google.co.zm", "google.co.zw", "google.com", "google.com.af", "google.com.ag", "google.com.ar", "google.com.au", "google.com.bd", "google.com.bh",
  "google.com.bn", "google.com.bo", "google.com.br", "google.com.bz", "google.com.co", "google.com.cu", "google.com.cy", "google.com.do",
  "google.com.ec", "google.com.eg", "google.com.et", "google.com.fj", "google.com.gh", "google.com.gi", "google.com.gt", "google.com.hk",
  "google.com.jm", "google.com.kh", "google.com.kw", "google.com.lb", "google.com.ly", "google.com.mm", "google.com.mt", "google.com.mx",
  "google.com.my", "google.com.na", "google.com.ng", "google.com.ni", "google.com.np", "google.com.om", "google.com.pa", "google.com.pe",
  "google.com.pg", "google.com.ph", "google.com.pk", "google.com.pr", "google.com.py", "google.com.qa", "google.com.sa", "google.com.sb",
  "google.com.sg", "google.com.sl", "google.com.sv", "google.com.tj", "google.com.tr", "google.com.tw", "google.com.ua", "google.com.uy",
  "google.com.vc", "google.com.vn", "google.cv", "google.cz", "google.de", "google.dj", "google.dk", "google.dm", "google.dz", "google.ee",
  "google.es", "google.fi", "google.fm", "google.fr", "google.ga", "google.ge", "google.gg", "google.gl", "google.gm", "google.gr", "google.gy",
  "google.hn", "google.hr", "google.ht", "google.hu", "google.ie", "google.im", "google.iq", "google.is", "google.it", "google.je", "google.jo",
  "google.kg", "google.ki", "google.kz", "google.la", "google.li", "google.lk", "google.lt", "google.lu", "google.lv", "google.md", "google.me",
  "google.mg", "google.mk", "google.ml", "google.mn", "google.mu", "google.mv", "google.mw", "google.ne", "google.nl", "google.no", "google.nr",
  "google.nu", "google.pl", "google.pn", "google.ps", "google.pt", "google.ro", "google.rs", "google.ru", "google.rw", "google.sc", "google.se",
  "google.sh", "google.si", "google.sk", "google.sm", "google.sn", "google.so", "google.sr", "google.st", "google.td", "google.tg", "google.tl",
  "google.tm", "google.tn", "google.to", "google.tt", "google.vu", "google.ws", "kagi.com", "go.mail.ru", "mojeek.com", "m.search.naver.com",
  "naver.com", "onesearch.com", "presearch.com", "lite.qwant.com", "qwant.com", "seznam.cz", "so.com", "m.sogou.com", "sogou.com", "startpage.com",
  "swisscows.com", "yahoo.co.jp", "ar.search.yahoo.com", "at.search.yahoo.com", "au.search.yahoo.com", "br.search.yahoo.com", "ca.search.yahoo.com",
  "ch.search.yahoo.com", "cl.search.yahoo.com", "co.search.yahoo.com", "de.search.yahoo.com", "dk.search.yahoo.com", "es.search.yahoo.com",
  "espanol.search.yahoo.com", "fi.search.yahoo.com", "fr.search.yahoo.com", "hk.search.yahoo.com", "id.search.yahoo.com", "in.search.yahoo.com",
  "it.search.yahoo.com", "malaysia.search.yahoo.com", "mx.search.yahoo.com", "nl.search.yahoo.com", "no.search.yahoo.com", "nz.search.yahoo.com",
  "pe.search.yahoo.com", "ph.search.yahoo.com", "pl.search.yahoo.com", "se.search.yahoo.com", "sg.search.yahoo.com", "th.search.yahoo.com",
  "tr.search.yahoo.com", "tw.search.yahoo.com", "uk.search.yahoo.com", "us.search.yahoo.com", "vn.search.yahoo.com", "yahoo.com", "yandex.by",
  "yandex.com", "yandex.com.tr", "yandex.fr", "yandex.kz", "yandex.ru", "yandex.ua", "yandex.uz", "yep.com"
]);
const SOCIAL = new Set([
  "facebook.com", "m.facebook.com", "l.facebook.com", "lm.facebook.com", "web.facebook.com", "instagram.com", "l.instagram.com", "messenger.com",
  "l.messenger.com", "threads.net", "threads.com", "x.com", "twitter.com", "t.co", "linkedin.com", "lnkd.in", "reddit.com", "old.reddit.com",
  "out.reddit.com", "amp.reddit.com", "youtube.com", "m.youtube.com", "youtu.be", "tiktok.com", "pinterest.com", "snapchat.com", "whatsapp.com",
  "web.telegram.org", "t.me", "discord.com", "bsky.app", "mastodon.social", "quora.com", "tumblr.com", "vk.com", "away.vk.com", "weibo.com",
  "news.ycombinator.com"
]);
const SEARCH_SOURCES = new Set([
  "aol", "ask", "baidu", "bing", "brave", "coccoc", "daum", "dogpile", "duckduckgo", "ecosia", "google", "kagi", "mojeek", "naver", "onesearch",
  "presearch", "qwant", "seznam", "sogou", "startpage", "swisscows", "yahoo", "yandex", "yep"
]);
const SOCIAL_SOURCES = new Set([
  "bsky", "discord", "facebook", "instagram", "linkedin", "mastodon", "messenger", "pinterest", "quora", "reddit", "snapchat", "telegram", "threads",
  "tiktok", "tumblr", "twitter", "vk", "weibo", "whatsapp", "x", "ycombinator", "youtube"
]);
const PAID_MEDIUMS = new Set([
  "cpc", "cpm", "cpv", "cpa", "ppc", "retargeting"
]);
const EMAIL = new Set([
  "email", "e-mail", "e_mail", "e mail"
]);
const CLICK_IDS = new Set([
  "gclid", "gbraid", "wbraid", "dclid", "msclkid"
]);
const PAID_PATTERN = new RegExp("^(.*cp.*|ppc|retargeting|paid.*)$");
const AI = [
  ["chatgpt", new Set([
  "chatgpt.com", "chat.openai.com"
]), new Set([
  "chatgpt.com", "chatgpt", "chat.openai.com"
])],
  ["perplexity", new Set([
  "perplexity.ai", "ai.perplexity.app"
]), new Set([
  "perplexity.ai", "perplexity"
])],
  ["gemini", new Set([
  "gemini.google.com"
]), new Set([
  "gemini.google.com", "gemini"
])],
  ["copilot", new Set([
  "copilot.microsoft.com", "copilot.cloud.microsoft"
]), new Set([
  "copilot.microsoft.com", "copilot.cloud.microsoft", "copilot"
])],
  ["claude", new Set([
  "claude.ai"
]), new Set([
  "claude.ai", "claude"
])],
  ["other", new Set([
  "andisearch.com", "ernie.baidu.com", "yiyan.baidu.com", "chatglm.cn", "chat.deepseek.com", "deepseek.com", "doubao.com", "duck.ai", "chat.felo.ai",
  "felo.ai", "chat.genspark.ai", "genspark.ai", "giga.chat", "grok.com", "iask.ai", "kimi.com", "komo.ai", "manus.im", "meta.ai", "chat.mistral.ai",
  "phind.com", "hey.pi.ai", "poe.com", "lumo.proton.me", "chat.qwen.ai", "sarvam.ai", "t3.chat", "hunyuan.tencent.com", "yuanbao.tencent.com",
  "venice.ai", "xinghuo.xfyun.cn", "you.com"
]), new Set([
  "andisearch.com", "ernie.baidu.com", "yiyan.baidu.com", "chatglm.cn", "chat.deepseek.com", "deepseek.com", "doubao.com", "duck.ai", "chat.felo.ai",
  "felo.ai", "chat.genspark.ai", "genspark.ai", "giga.chat", "grok.com", "iask.ai", "kimi.com", "komo.ai", "manus.im", "meta.ai", "chat.mistral.ai",
  "phind.com", "hey.pi.ai", "poe.com", "lumo.proton.me", "chat.qwen.ai", "sarvam.ai", "t3.chat", "hunyuan.tencent.com", "yuanbao.tencent.com",
  "venice.ai", "xinghuo.xfyun.cn", "you.com", "deepseek", "grok"
])],
];

const clean = (value) => String(value ?? "").replace(/^ +| +$/g, "").toLowerCase();

export function referrerHost(referrer) {
  let text = clean(referrer);
  if (text.includes("://")) text = text.slice(text.indexOf("://") + 3);
  else if (text.startsWith("//")) text = text.slice(2);
  text = text.split(/[/?#]/)[0];
  text = text.slice(text.lastIndexOf("@") + 1);
  text = text.startsWith("[") ? text.split("]")[0] + "]" : text.split(":")[0];
  return text.replace(/\.+$/, "").replace(/^www\./, "");
}

function aiSource(host, source) {
  if (source) for (const [id, , sources] of AI) if (sources.has(source)) return id;
  if (host) for (const [id, hosts] of AI) if (hosts.has(host)) return id;
  return null;
}

// click_id is the NAME of a click-id parameter (for example "gclid"), never its value.
export function classify({ referrer, utm_source, utm_medium, click_id, is_test = false, own_hosts = [] } = {}) {
  const out = (channel, ai = null) => ({ channel, ai_source: ai });
  if (is_test) return out("test");
  let host = referrerHost(referrer);
  if (own_hosts.map(referrerHost).includes(host)) host = "";
  const source = clean(utm_source);
  const medium = clean(utm_medium);
  if (CLICK_IDS.has(clean(click_id)) || PAID_MEDIUMS.has(medium) || PAID_PATTERN.test(medium)) {
    if (SEARCH.has(host) || SEARCH.has(source) || SEARCH_SOURCES.has(source)) return out("paid_search");
    if (SOCIAL.has(host) || SOCIAL.has(source) || SOCIAL_SOURCES.has(source)) return out("paid_social");
    return out("other_paid");
  }
  if (EMAIL.has(medium) || EMAIL.has(source)) return out("email");
  const ai = aiSource(host, source);
  if (ai) return out("ai_assistant", ai);
  if (SOCIAL.has(host)) return out("organic_social");
  if (SEARCH.has(host) || medium === "organic") return out("organic_search");
  if (host || source || medium) return out("referral");
  return out("direct");
}
