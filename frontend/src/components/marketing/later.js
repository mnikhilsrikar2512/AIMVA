// For code the first screen doesn't need (three.js): starts the download once the page has loaded and the browser is idle,
// so it never competes with the words and pictures people came to see.
const loaded = () => new Promise((done) => (document.readyState === "complete" ? done() : window.addEventListener("load", done, { once: true })));
const idle = () => new Promise((done) => (window.requestIdleCallback ? window.requestIdleCallback(done, { timeout: 1500 }) : setTimeout(done, 200)));

export const afterFirstPaint = (load) => loaded().then(idle).then(load);
