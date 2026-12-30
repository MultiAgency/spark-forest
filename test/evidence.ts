// What a browser was doing, kept for a run nobody watched. CI loads this ahead of
// each browser test with NODE_OPTIONS=--import and SPARK_EVIDENCE, a directory.
// Every visit leaves a trace and a picture of each page it still had open. Open a
// trace with: npx playwright show-trace FILE
import path from "node:path";
import { chromium, firefox, webkit, type Browser, type BrowserContext } from "playwright";

const out = process.env.SPARK_EVIDENCE;
let visits = 0;

function record(browser: Browser, dir: string) {
  const open = new Set<() => Promise<void>>();
  const begin = browser.newContext.bind(browser), end = browser.close.bind(browser);
  browser.newContext = async options => {
    const context: BrowserContext = await begin(options);
    const name = path.join(dir, `${path.basename(process.argv[1] ?? "run", ".ts")}-${process.pid}-${++visits}`);
    await context.tracing.start({snapshots:true});
    // Losing the evidence must never change what the test found.
    const save = async () => {
      if (!open.delete(save)) return;
      for (const [index, page] of context.pages().entries())
        await page.screenshot({path:`${name}-page${index + 1}.png`, timeout:5000}).catch(() => {});
      await context.tracing.stop({path:`${name}.zip`}).catch(error => console.error(`No trace for ${name}: ${error}`));
    };
    open.add(save);
    const close = context.close.bind(context);
    context.close = async options => { await save(); await close(options); };
    return context;
  };
  browser.close = async options => { for (const save of [...open]) await save(); await end(options); };
}

if (out) for (const engine of [chromium, firefox, webkit]) {
  const launch = engine.launch.bind(engine);
  engine.launch = async options => {
    const browser = await launch(options);
    record(browser, out);
    return browser;
  };
}
