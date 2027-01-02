// Build step: tells the browser which files the opened page needs while it is still reading index.html, instead of after
// the main script has arrived and run. In the app it also asks for
// what the first screen shows (lib/api.js picks the answers up). On a slow phone that saves a full round trip. Names are checked at build time.
const APP = "components/AppLayout.jsx";
const PAGES = {
  "/": ["pages/Landing.jsx"], "/pricing": ["pages/marketing/Pricing.jsx"], "/tour": ["pages/marketing/Tour.jsx"],
  "/login": ["pages/Auth.jsx"], "/signup": ["pages/Auth.jsx"], "/start": ["pages/Start.jsx"],
  "/app": [APP, "pages/app/Dashboard.jsx"], "/app/leads": [APP, "pages/app/Leads.jsx"], "/app/results": [APP, "pages/app/Command.jsx"],
  "/app/campaigns": [APP, "pages/app/Ads.jsx"], "/app/pages": [APP, "pages/app/Websites.jsx"], "/app/calls": [APP, "pages/app/VoiceAgent.jsx"],
  "/app/pictures": [APP, "pages/app/ImageGen.jsx"], "/app/videos": [APP, "pages/app/VideoGen.jsx"], "/app/whatsapp": [APP, "pages/app/WhatsApp.jsx"],
  "/app/posts": [APP, "pages/app/Posts.jsx"], "/app/brand": [APP, "pages/app/Brand.jsx"], "/app/new": [APP, "pages/app/SomethingNew.jsx"], "/app/web-address": [APP, "pages/app/Hosting.jsx"],
  "/app/settings": [APP, "pages/app/Settings.jsx"], "/app/projects": [APP, "pages/app/Projects.jsx"], "/app/calendar": [APP, "pages/app/Calendar.jsx"],
};
// What the first screen asks the server for. Only on a plain address (filters change the question) and not for a
// view-only client, who is refused some of it. Out of step with the page, it only costs the head start.
const ALWAYS = ["/api/onboarding", "/api/projects", "/api/story"];
const DATA = {
  "/app": ["/api/today?since=SINCE", "/api/command/overview?days=7", "/api/campaigns?platform=meta", "/api/sites"],
  "/app/leads": ["/api/leads?q=&source=&stage=&sort=SORT&limit=500", "/api/leads/summary", "/api/integrations"],
  "/app/results": ["/api/command/overview?days=30", "/api/analytics/overview?days=30"],
  "/app/settings": ["/api/integrations", "/api/agents", "/api/voice/missed-call"],
  "/app/campaigns": ["/api/campaigns?platform=PLATFORM", "/api/integrations", "/api/sites", "/api/brand"],
  "/app/pages": ["/api/sites", "/api/brand"],
  "/app/pictures": ["/api/content/assets?kind=image", "/api/providers/options?kind=image", "/api/brand"],
  "/app/videos": ["/api/content/assets?kind=video", "/api/providers/options?kind=video", "/api/brand"],
  "/app/calls": ["/api/voice/agents", "/api/voice/languages", "/api/voice/calls", "/api/integrations"],
  "/app/posts": ["/api/social/drafts", "/api/social/posts"],
  "/app/brand": ["/api/brand"],
};
// The picture that fills the first screen is named in the page's first answer: how many to fetch early, and at which width
// (phone, wider screen). Same widths as the page asks for, or it would be fetched twice.
const PICTURES = { "/app/campaigns": [1, 640, 960], "/app/pictures": [2, 480, 480] };
const HERO = "/samples/dental-d.webp";  // the landing page's largest picture

export function firstLoad() {
  return {
    name: "aimva-first-load",
    apply: "build",
    transformIndexHtml: {
      order: "post",
      handler(html, { bundle }) {
        const chunks = Object.values(bundle).filter((c) => c.type === "chunk");
        const entry = chunks.find((c) => c.isEntry);
        const files = [];
        const at = (f) => (files.includes(f) ? files.indexOf(f) : files.push(f) - 1);
        const needs = (modules) => {
          const seen = new Set([entry.fileName, ...entry.imports]), out = [];
          const visit = (c) => {
            if (!c || seen.has(c.fileName)) return;
            seen.add(c.fileName);
            [c.fileName, ...(c.viteMetadata?.importedCss || [])].forEach((f) => out.push(at(f.replace("assets/", ""))));
            c.imports.forEach((f) => visit(bundle[f]));
          };
          for (const m of modules) {
            const c = chunks.find((x) => x.moduleIds.some((id) => id.endsWith(`/src/${m}`)));
            if (!c) throw new Error(`scripts/first-load.mjs: ${m} is gone. Update the list.`);
            visit(c);
          }
          return out;
        };
        const pages = Object.fromEntries(Object.entries(PAGES).map(([path, modules]) => [path, needs(modules)]));
        const code = `(function(f,p,d,b){var w=location.pathname.replace(/\\/$/,"").split("/"),a=w[1]==="app"?w.slice(0,3).join("/"):w.join("/")||"/";`
          + `function add(h,s){var l=document.createElement("link");l.rel=s?"preload":"modulepreload";if(s)l.as=s;if(s!=="image")l.crossOrigin="";else l.fetchPriority="high";l.href=h;document.head.appendChild(l)}`
          + `(p[a]||[]).forEach(function(i){add("/assets/"+f[i],/css$/.test(f[i])?"style":"")});if(w[1]==="app"){var e=window.__early={},g=function(u){var q=e[u]=fetch(u,{credentials:"include"});return q.then(function(r){return r.ok?r.clone().text():""}).then(function(x){q.text=x;return x})["catch"](function(){delete e[u]})},s="needs";try{s=localStorage.getItem("aimva:leads-sort")||s}catch(x){}g("/api/auth/me").then(function(x){if(!x)return;var m=JSON.parse(x);var k=m.workspace,c=k&&k.role==="client",t=Date.now(),n="";if(a==="/app"){try{n=localStorage.getItem("aimva.home.seen:"+m.user.id+":"+(k?k.id:"own"))}catch(x){}n=window.__homeSince=n&&t-Date.parse(n)>36e5?n:new Date(t-864e5).toISOString()}${JSON.stringify(ALWAYS)}.concat(c||location.search?[]:d[a]||[]).forEach(function(u,i){var q=g(u.replace("SORT",s).replace("SINCE",encodeURIComponent(n)).replace("PLATFORM",w[3]||"meta"));var v=b[a];if(v&&i===${ALWAYS.length})q.then(function(x){(x.match(/\\/api\\/files\\/[^"?\\s]+\\.(jpe?g|png|webp)/gi)||[]).filter(function(y,j,z){return z.indexOf(y)===j}).slice(0,v[0]).forEach(function(y){add(y+"?w="+v[innerWidth<640?1:2],"image")})})})}).catch(function(){})}if(a==="/")add("${HERO}","image")})(${JSON.stringify(files)},${JSON.stringify(pages)},${JSON.stringify(DATA)},${JSON.stringify(PICTURES)})`;
        return { html, tags: [{ tag: "script", children: code, injectTo: "head" }] };
      },
    },
  };
}
