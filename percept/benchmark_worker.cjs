'use strict';
// Trusted JSON-lines transport. Each scene owns its disposable offline contexts.
const {createInterface} = require('node:readline');

async function serve(handler) {
  const [modulePath, executablePath] = process.argv.slice(2);
  const {chromium} = require(modulePath);
  const browser = await chromium.launch({headless:true, ...(executablePath ? {executablePath} : {channel:'chrome'})});
  const lines = createInterface({input:process.stdin, crlfDelay:Infinity});
  try {
    for await (const line of lines) {
      let response;
      try {
        const {operation, ...fields} = JSON.parse(line);
        response = {ok:true, value:await handler(browser, operation, fields)};
      } catch (error) {
        response = {ok:false, error:error.message};
      }
      process.stdout.write(JSON.stringify(response) + '\n');
    }
  } finally {
    lines.close();
    await browser.close();
  }
}

function serveScenes(handler) {
  return serve(handler).catch(error => { console.error(error); process.exitCode = 1; });
}

module.exports = {serveScenes};
