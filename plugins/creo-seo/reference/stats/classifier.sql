-- GENERATED from channel-ruleset.json version 1.1.0. Do not edit.
-- Input table (or view) session_touch: id, referrer_host, utm_source, utm_medium,
-- click_id (parameter NAME such as gclid, or NULL), is_test (1 or 0),
-- is_own_referrer (1 or 0). Output: id, channel, ai_source.
WITH raw AS (
  SELECT id,
    lower(trim(coalesce(referrer_host, ''))) AS h,
    lower(trim(coalesce(utm_source, ''))) AS source,
    lower(trim(coalesce(utm_medium, ''))) AS medium,
    lower(trim(coalesce(click_id, ''))) AS click,
    is_test, is_own_referrer
  FROM session_touch
),
n AS (
  SELECT id, source, medium, click, is_test,
    CASE WHEN is_own_referrer = 1 THEN ''
         WHEN substr(h, 1, 4) = 'www.' THEN substr(h, 5) ELSE h END AS host
  FROM raw
),
f AS (
  SELECT id, host, source, medium, is_test,
    CASE WHEN click IN (
        'gclid', 'gbraid', 'wbraid', 'dclid', 'msclkid'
      )
      OR medium IN (
        'cpc', 'cpm', 'cpv', 'cpa', 'ppc', 'retargeting'
      )
      OR medium LIKE '%cp%' OR medium LIKE 'ppc' OR medium LIKE 'retargeting' OR medium LIKE 'paid%' THEN 1 ELSE 0 END AS paid,
    CASE WHEN source IN (
        'search.aol.com', 'ask.com', 'baidu.com', 'm.baidu.com', 'bing.com', 'cn.bing.com', 'search.brave.com', 'coccoc.com', 'daum.net',
        'dogpile.com', 'duckduckgo.com', 'ecosia.org', 'google.ad', 'google.ae', 'google.al', 'google.am', 'google.as', 'google.at', 'google.az',
        'google.ba', 'google.be', 'google.bf', 'google.bg', 'google.bi', 'google.bj', 'google.bs', 'google.bt', 'google.by', 'google.ca',
        'google.cat', 'google.cd', 'google.cf', 'google.cg', 'google.ch', 'google.ci', 'google.cl', 'google.cm', 'google.cn', 'google.co.ao',
        'google.co.bw', 'google.co.ck', 'google.co.cr', 'google.co.id', 'google.co.il', 'google.co.in', 'google.co.jp', 'google.co.ke',
        'google.co.kr', 'google.co.ls', 'google.co.ma', 'google.co.mz', 'google.co.nz', 'google.co.th', 'google.co.tz', 'google.co.ug',
        'google.co.uk', 'google.co.uz', 'google.co.ve', 'google.co.vi', 'google.co.za', 'google.co.zm', 'google.co.zw', 'google.com', 'google.com.af',
        'google.com.ag', 'google.com.ar', 'google.com.au', 'google.com.bd', 'google.com.bh', 'google.com.bn', 'google.com.bo', 'google.com.br',
        'google.com.bz', 'google.com.co', 'google.com.cu', 'google.com.cy', 'google.com.do', 'google.com.ec', 'google.com.eg', 'google.com.et',
        'google.com.fj', 'google.com.gh', 'google.com.gi', 'google.com.gt', 'google.com.hk', 'google.com.jm', 'google.com.kh', 'google.com.kw',
        'google.com.lb', 'google.com.ly', 'google.com.mm', 'google.com.mt', 'google.com.mx', 'google.com.my', 'google.com.na', 'google.com.ng',
        'google.com.ni', 'google.com.np', 'google.com.om', 'google.com.pa', 'google.com.pe', 'google.com.pg', 'google.com.ph', 'google.com.pk',
        'google.com.pr', 'google.com.py', 'google.com.qa', 'google.com.sa', 'google.com.sb', 'google.com.sg', 'google.com.sl', 'google.com.sv',
        'google.com.tj', 'google.com.tr', 'google.com.tw', 'google.com.ua', 'google.com.uy', 'google.com.vc', 'google.com.vn', 'google.cv',
        'google.cz', 'google.de', 'google.dj', 'google.dk', 'google.dm', 'google.dz', 'google.ee', 'google.es', 'google.fi', 'google.fm', 'google.fr',
        'google.ga', 'google.ge', 'google.gg', 'google.gl', 'google.gm', 'google.gr', 'google.gy', 'google.hn', 'google.hr', 'google.ht', 'google.hu',
        'google.ie', 'google.im', 'google.iq', 'google.is', 'google.it', 'google.je', 'google.jo', 'google.kg', 'google.ki', 'google.kz', 'google.la',
        'google.li', 'google.lk', 'google.lt', 'google.lu', 'google.lv', 'google.md', 'google.me', 'google.mg', 'google.mk', 'google.ml', 'google.mn',
        'google.mu', 'google.mv', 'google.mw', 'google.ne', 'google.nl', 'google.no', 'google.nr', 'google.nu', 'google.pl', 'google.pn', 'google.ps',
        'google.pt', 'google.ro', 'google.rs', 'google.ru', 'google.rw', 'google.sc', 'google.se', 'google.sh', 'google.si', 'google.sk', 'google.sm',
        'google.sn', 'google.so', 'google.sr', 'google.st', 'google.td', 'google.tg', 'google.tl', 'google.tm', 'google.tn', 'google.to', 'google.tt',
        'google.vu', 'google.ws', 'kagi.com', 'go.mail.ru', 'mojeek.com', 'm.search.naver.com', 'naver.com', 'onesearch.com', 'presearch.com',
        'lite.qwant.com', 'qwant.com', 'seznam.cz', 'so.com', 'm.sogou.com', 'sogou.com', 'startpage.com', 'swisscows.com', 'yahoo.co.jp',
        'ar.search.yahoo.com', 'at.search.yahoo.com', 'au.search.yahoo.com', 'br.search.yahoo.com', 'ca.search.yahoo.com', 'ch.search.yahoo.com',
        'cl.search.yahoo.com', 'co.search.yahoo.com', 'de.search.yahoo.com', 'dk.search.yahoo.com', 'es.search.yahoo.com', 'espanol.search.yahoo.com',
        'fi.search.yahoo.com', 'fr.search.yahoo.com', 'hk.search.yahoo.com', 'id.search.yahoo.com', 'in.search.yahoo.com', 'it.search.yahoo.com',
        'malaysia.search.yahoo.com', 'mx.search.yahoo.com', 'nl.search.yahoo.com', 'no.search.yahoo.com', 'nz.search.yahoo.com',
        'pe.search.yahoo.com', 'ph.search.yahoo.com', 'pl.search.yahoo.com', 'se.search.yahoo.com', 'sg.search.yahoo.com', 'th.search.yahoo.com',
        'tr.search.yahoo.com', 'tw.search.yahoo.com', 'uk.search.yahoo.com', 'us.search.yahoo.com', 'vn.search.yahoo.com', 'yahoo.com', 'yandex.by',
        'yandex.com', 'yandex.com.tr', 'yandex.fr', 'yandex.kz', 'yandex.ru', 'yandex.ua', 'yandex.uz', 'yep.com', 'aol', 'ask', 'baidu', 'bing',
        'brave', 'coccoc', 'daum', 'dogpile', 'duckduckgo', 'ecosia', 'google', 'kagi', 'mojeek', 'naver', 'onesearch', 'presearch', 'qwant',
        'seznam', 'sogou', 'startpage', 'swisscows', 'yahoo', 'yandex', 'yep'
      ) THEN 1 ELSE 0 END AS search_src,
    CASE WHEN source IN (
        'facebook.com', 'm.facebook.com', 'l.facebook.com', 'lm.facebook.com', 'web.facebook.com', 'instagram.com', 'l.instagram.com',
        'messenger.com', 'l.messenger.com', 'threads.net', 'threads.com', 'x.com', 'twitter.com', 't.co', 'linkedin.com', 'lnkd.in', 'reddit.com',
        'old.reddit.com', 'out.reddit.com', 'amp.reddit.com', 'youtube.com', 'm.youtube.com', 'youtu.be', 'tiktok.com', 'pinterest.com',
        'snapchat.com', 'whatsapp.com', 'web.telegram.org', 't.me', 'discord.com', 'bsky.app', 'mastodon.social', 'quora.com', 'tumblr.com', 'vk.com',
        'away.vk.com', 'weibo.com', 'news.ycombinator.com', 'bsky', 'discord', 'facebook', 'instagram', 'linkedin', 'mastodon', 'messenger',
        'pinterest', 'quora', 'reddit', 'snapchat', 'telegram', 'threads', 'tiktok', 'tumblr', 'twitter', 'vk', 'weibo', 'whatsapp', 'x',
        'ycombinator', 'youtube'
      ) THEN 1 ELSE 0 END AS social_src,
    CASE WHEN host IN (
        'search.aol.com', 'ask.com', 'baidu.com', 'm.baidu.com', 'bing.com', 'cn.bing.com', 'search.brave.com', 'coccoc.com', 'daum.net',
        'dogpile.com', 'duckduckgo.com', 'ecosia.org', 'google.ad', 'google.ae', 'google.al', 'google.am', 'google.as', 'google.at', 'google.az',
        'google.ba', 'google.be', 'google.bf', 'google.bg', 'google.bi', 'google.bj', 'google.bs', 'google.bt', 'google.by', 'google.ca',
        'google.cat', 'google.cd', 'google.cf', 'google.cg', 'google.ch', 'google.ci', 'google.cl', 'google.cm', 'google.cn', 'google.co.ao',
        'google.co.bw', 'google.co.ck', 'google.co.cr', 'google.co.id', 'google.co.il', 'google.co.in', 'google.co.jp', 'google.co.ke',
        'google.co.kr', 'google.co.ls', 'google.co.ma', 'google.co.mz', 'google.co.nz', 'google.co.th', 'google.co.tz', 'google.co.ug',
        'google.co.uk', 'google.co.uz', 'google.co.ve', 'google.co.vi', 'google.co.za', 'google.co.zm', 'google.co.zw', 'google.com', 'google.com.af',
        'google.com.ag', 'google.com.ar', 'google.com.au', 'google.com.bd', 'google.com.bh', 'google.com.bn', 'google.com.bo', 'google.com.br',
        'google.com.bz', 'google.com.co', 'google.com.cu', 'google.com.cy', 'google.com.do', 'google.com.ec', 'google.com.eg', 'google.com.et',
        'google.com.fj', 'google.com.gh', 'google.com.gi', 'google.com.gt', 'google.com.hk', 'google.com.jm', 'google.com.kh', 'google.com.kw',
        'google.com.lb', 'google.com.ly', 'google.com.mm', 'google.com.mt', 'google.com.mx', 'google.com.my', 'google.com.na', 'google.com.ng',
        'google.com.ni', 'google.com.np', 'google.com.om', 'google.com.pa', 'google.com.pe', 'google.com.pg', 'google.com.ph', 'google.com.pk',
        'google.com.pr', 'google.com.py', 'google.com.qa', 'google.com.sa', 'google.com.sb', 'google.com.sg', 'google.com.sl', 'google.com.sv',
        'google.com.tj', 'google.com.tr', 'google.com.tw', 'google.com.ua', 'google.com.uy', 'google.com.vc', 'google.com.vn', 'google.cv',
        'google.cz', 'google.de', 'google.dj', 'google.dk', 'google.dm', 'google.dz', 'google.ee', 'google.es', 'google.fi', 'google.fm', 'google.fr',
        'google.ga', 'google.ge', 'google.gg', 'google.gl', 'google.gm', 'google.gr', 'google.gy', 'google.hn', 'google.hr', 'google.ht', 'google.hu',
        'google.ie', 'google.im', 'google.iq', 'google.is', 'google.it', 'google.je', 'google.jo', 'google.kg', 'google.ki', 'google.kz', 'google.la',
        'google.li', 'google.lk', 'google.lt', 'google.lu', 'google.lv', 'google.md', 'google.me', 'google.mg', 'google.mk', 'google.ml', 'google.mn',
        'google.mu', 'google.mv', 'google.mw', 'google.ne', 'google.nl', 'google.no', 'google.nr', 'google.nu', 'google.pl', 'google.pn', 'google.ps',
        'google.pt', 'google.ro', 'google.rs', 'google.ru', 'google.rw', 'google.sc', 'google.se', 'google.sh', 'google.si', 'google.sk', 'google.sm',
        'google.sn', 'google.so', 'google.sr', 'google.st', 'google.td', 'google.tg', 'google.tl', 'google.tm', 'google.tn', 'google.to', 'google.tt',
        'google.vu', 'google.ws', 'kagi.com', 'go.mail.ru', 'mojeek.com', 'm.search.naver.com', 'naver.com', 'onesearch.com', 'presearch.com',
        'lite.qwant.com', 'qwant.com', 'seznam.cz', 'so.com', 'm.sogou.com', 'sogou.com', 'startpage.com', 'swisscows.com', 'yahoo.co.jp',
        'ar.search.yahoo.com', 'at.search.yahoo.com', 'au.search.yahoo.com', 'br.search.yahoo.com', 'ca.search.yahoo.com', 'ch.search.yahoo.com',
        'cl.search.yahoo.com', 'co.search.yahoo.com', 'de.search.yahoo.com', 'dk.search.yahoo.com', 'es.search.yahoo.com', 'espanol.search.yahoo.com',
        'fi.search.yahoo.com', 'fr.search.yahoo.com', 'hk.search.yahoo.com', 'id.search.yahoo.com', 'in.search.yahoo.com', 'it.search.yahoo.com',
        'malaysia.search.yahoo.com', 'mx.search.yahoo.com', 'nl.search.yahoo.com', 'no.search.yahoo.com', 'nz.search.yahoo.com',
        'pe.search.yahoo.com', 'ph.search.yahoo.com', 'pl.search.yahoo.com', 'se.search.yahoo.com', 'sg.search.yahoo.com', 'th.search.yahoo.com',
        'tr.search.yahoo.com', 'tw.search.yahoo.com', 'uk.search.yahoo.com', 'us.search.yahoo.com', 'vn.search.yahoo.com', 'yahoo.com', 'yandex.by',
        'yandex.com', 'yandex.com.tr', 'yandex.fr', 'yandex.kz', 'yandex.ru', 'yandex.ua', 'yandex.uz', 'yep.com'
      ) THEN 1 ELSE 0 END AS search_ref,
    CASE WHEN host IN (
        'facebook.com', 'm.facebook.com', 'l.facebook.com', 'lm.facebook.com', 'web.facebook.com', 'instagram.com', 'l.instagram.com',
        'messenger.com', 'l.messenger.com', 'threads.net', 'threads.com', 'x.com', 'twitter.com', 't.co', 'linkedin.com', 'lnkd.in', 'reddit.com',
        'old.reddit.com', 'out.reddit.com', 'amp.reddit.com', 'youtube.com', 'm.youtube.com', 'youtu.be', 'tiktok.com', 'pinterest.com',
        'snapchat.com', 'whatsapp.com', 'web.telegram.org', 't.me', 'discord.com', 'bsky.app', 'mastodon.social', 'quora.com', 'tumblr.com', 'vk.com',
        'away.vk.com', 'weibo.com', 'news.ycombinator.com'
      ) THEN 1 ELSE 0 END AS social_ref,
    CASE WHEN medium IN (
        'email', 'e-mail', 'e_mail', 'e mail'
      )
      OR source IN (
        'email', 'e-mail', 'e_mail', 'e mail'
      ) THEN 1 ELSE 0 END AS email,
    CASE
      WHEN source IN (
        'chatgpt.com', 'chatgpt', 'chat.openai.com'
      ) THEN 'chatgpt'
      WHEN source IN (
        'perplexity.ai', 'perplexity'
      ) THEN 'perplexity'
      WHEN source IN (
        'gemini.google.com', 'gemini'
      ) THEN 'gemini'
      WHEN source IN (
        'copilot.microsoft.com', 'copilot.cloud.microsoft', 'copilot'
      ) THEN 'copilot'
      WHEN source IN (
        'claude.ai', 'claude'
      ) THEN 'claude'
      WHEN source IN (
        'andisearch.com', 'ernie.baidu.com', 'yiyan.baidu.com', 'chatglm.cn', 'chat.deepseek.com', 'deepseek.com', 'doubao.com', 'duck.ai',
        'chat.felo.ai', 'felo.ai', 'chat.genspark.ai', 'genspark.ai', 'giga.chat', 'grok.com', 'iask.ai', 'kimi.com', 'komo.ai', 'manus.im',
        'meta.ai', 'chat.mistral.ai', 'phind.com', 'hey.pi.ai', 'poe.com', 'lumo.proton.me', 'chat.qwen.ai', 'sarvam.ai', 't3.chat',
        'hunyuan.tencent.com', 'yuanbao.tencent.com', 'venice.ai', 'xinghuo.xfyun.cn', 'you.com', 'deepseek', 'grok'
      ) THEN 'other'
      WHEN host IN (
        'chatgpt.com', 'chat.openai.com'
      ) THEN 'chatgpt'
      WHEN host IN (
        'perplexity.ai', 'ai.perplexity.app'
      ) THEN 'perplexity'
      WHEN host IN (
        'gemini.google.com'
      ) THEN 'gemini'
      WHEN host IN (
        'copilot.microsoft.com', 'copilot.cloud.microsoft'
      ) THEN 'copilot'
      WHEN host IN (
        'claude.ai'
      ) THEN 'claude'
      WHEN host IN (
        'andisearch.com', 'ernie.baidu.com', 'yiyan.baidu.com', 'chatglm.cn', 'chat.deepseek.com', 'deepseek.com', 'doubao.com', 'duck.ai',
        'chat.felo.ai', 'felo.ai', 'chat.genspark.ai', 'genspark.ai', 'giga.chat', 'grok.com', 'iask.ai', 'kimi.com', 'komo.ai', 'manus.im',
        'meta.ai', 'chat.mistral.ai', 'phind.com', 'hey.pi.ai', 'poe.com', 'lumo.proton.me', 'chat.qwen.ai', 'sarvam.ai', 't3.chat',
        'hunyuan.tencent.com', 'yuanbao.tencent.com', 'venice.ai', 'xinghuo.xfyun.cn', 'you.com'
      ) THEN 'other'
    END AS ai
  FROM n
),
c AS (
  SELECT id, ai,
    CASE
      WHEN is_test = 1 THEN 'test'
      WHEN paid = 1 AND (search_ref = 1 OR search_src = 1) THEN 'paid_search'
      WHEN paid = 1 AND (social_ref = 1 OR social_src = 1) THEN 'paid_social'
      WHEN paid = 1 THEN 'other_paid'
      WHEN email = 1 THEN 'email'
      WHEN ai IS NOT NULL THEN 'ai_assistant'
      WHEN social_ref = 1 THEN 'organic_social'
      WHEN search_ref = 1 OR medium = 'organic' THEN 'organic_search'
      WHEN host <> '' OR source <> '' OR medium <> '' THEN 'referral'
      ELSE 'direct'
    END AS channel
  FROM f
)
SELECT id, channel, CASE WHEN channel = 'ai_assistant' THEN ai END AS ai_source
FROM c
