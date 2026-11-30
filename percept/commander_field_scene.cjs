'use strict';
const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot, editFocusedField} = require('./decklab_worker.cjs');

const options = {entry:true, keyboard:true, fieldSelector:'input[type=search]'};
const html = `<!doctype html><meta charset="utf-8">
<style>
  body {font:14px Arial;}
  dialog {box-sizing:border-box;width:340px;height:190px;padding:8px;border:1px solid;}
  header {height:30px;}
  section {display:grid;grid-template-columns:140px 120px;align-items:center;gap:8px;height:64px;}
  span {text-align:right;}
  input {box-sizing:border-box;width:120px;height:34px;}
  input:focus-visible {outline:3px solid #112255;outline-offset:-3px;}
</style>
<main id="main"><dialog><header></header><section id="target"><span>Commander search</span><input type="search" id="commander"></section>
<section id="neighbour"><span>Deck notes</span><input type="search" id="notes"></section></dialog></main>`;

let context, page, scene, field;

async function capture() {
  await field?.dispose();
  const observed = await snapshot(page, {...options, retainFocus:true});
  scene = observed.scene;
  field = observed.field;
  return scene;
}

function inspect() {
  return page.evaluate(() => {
    const entries = [...document.querySelectorAll('dialog input')];
    const text = [...document.querySelectorAll('dialog span')];
    const bounds = element => {
      const b = element.getBoundingClientRect();
      return {x:b.x, y:b.y, width:b.width, height:b.height};
    };
    const labelBounds = element => {
      const range = document.createRange();
      range.selectNodeContents(element);
      return bounds(range);
    };
    return {focus:document.activeElement.id, values:Object.fromEntries(entries.map(e => [e.id,e.value])),
      fields:Object.fromEntries(entries.map(e => [e.id,bounds(e)])),
      labels:Object.fromEntries(text.map(e => [e.textContent,labelBounds(e)])),
      events:window.received.slice()};
  });
}

async function run(browser, operation, req) {
  if (operation === 'start') {
    context = await browser.newContext({viewport:{width:393,height:520},offline:true});
    page = await context.newPage();
    await page.setContent(html);
    await page.evaluate(({focus,heading,reversed,above}) => {
      const dialog = document.querySelector('dialog');
      if (reversed) dialog.append(document.querySelector('#target'));
      if (heading) dialog.querySelector('header').append(document.querySelector('#target span'));
      if (heading) document.querySelector('#commander').style.gridColumn = '2';
      if (above) {
        const target = document.querySelector('#target');
        target.style.position = 'relative';
        const label = target.querySelector('span');
        Object.assign(label.style, {position:'absolute',left:'136px',width:'144px',bottom:'59px',
          whiteSpace:'nowrap',textAlign:'center'});
        document.querySelector('#commander').style.gridColumn = '2';
      }
      dialog.showModal();
      window.received = [];
      for (const name of ['beforeinput','input']) {
        document.addEventListener(name, event => window.received.push({
          type:name,id:event.target.id,trusted:event.isTrusted,data:event.data}),true);
      }
      document.getElementById(focus).focus();
    },req);
    return {browser:browser.version(),initial:await inspect()};
  }
  if (operation === 'capture') return capture();
  if (operation === 'type_text') {
    const result = await editFocusedField(page,field,'insert',req.text,scene,options);
    return {accepted:result.accepted,changed:result.changed,scene:await capture()};
  }
  if (operation === 'inspect') return inspect();
  if (operation === 'finish') {
    await field?.dispose();
    field = null;
    await context.close();
    return {disposed:!browser.contexts().includes(context)};
  }
  throw Error('Unsupported field association scene operation');
}

serveScenes(run);
