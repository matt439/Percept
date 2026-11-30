'use strict';
const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot, editFocusedField} = require('./decklab_worker.cjs');

const markup = `<!doctype html><meta charset=utf-8>
<style>
  dialog {width:220px; padding:12px; font:16px Arial;}
  input {box-sizing:border-box; width:100%; height:36px; font:inherit;}
  input:focus-visible {box-shadow:0 0 0 3px blue;}
  output {display:block;}
</style>
<main id="main"><dialog><input class="search-input" type="search" id="query" value="Mrwyn">
<output id="status">Empty results</output><input id="other" value="other"></dialog></main>`;
let context, page, scene, field;

async function capture() {
  await field?.dispose();
  const result = await snapshot(page, {entry:true, retainFocus:true});
  field = result.field;
  scene = result.scene;
  return scene;
}

async function run(browser, operation, request) {
  if (operation === 'start') {
    context = await browser.newContext({viewport:{width:400,height:640}, offline:true});
    page = await context.newPage();
    await page.setContent(markup);
    await page.evaluate(() => {
      document.querySelector('dialog').showModal();
      const query = document.querySelector('#query');
      query.focus();
      query.setSelectionRange(query.value.length, query.value.length);
      window.editEvents = [];
      for (const name of ['keydown','beforeinput','input']) {
        document.addEventListener(name, event => {
          window.editEvents.push({name, target:event.target.id, trusted:event.isTrusted,
            key:event.key ?? null, ctrl:event.ctrlKey ?? false});
          if (name === 'input') document.querySelector('#status').value = 'Updated query';
        }, true);
      }
    });
    return {browser:browser.version()};
  }
  if (operation === 'capture') return capture();
  if (operation === 'key' || operation === 'type_text') {
    if (operation === 'key' && request.chord !== 'Control+A') throw Error('Unsupported key');
    const result = await editFocusedField(page, field, operation === 'key' ? 'select' : 'insert', request.text, scene);
    return {accepted:result.accepted, changed:result.changed, scene:await capture()};
  }
  if (operation === 'prepare') {
    await page.evaluate(() => {
      const field = document.querySelector('#query');
      field.disabled = false;
      field.readOnly = false;
      field.focus();
      field.setSelectionRange(field.value.length, field.value.length);
    });
    return true;
  }
  if (operation === 'mutate') {
    await page.evaluate(variant => {
      const field = document.querySelector('#query');
      if (variant === 'focus') document.querySelector('#other').focus();
      else if (variant === 'readonly') field.readOnly = true;
      else if (variant === 'disabled') field.disabled = true;
      else if (variant === 'replace') {
        const replacement = field.cloneNode(true);
        replacement.value = field.value;
        field.replaceWith(replacement);
        replacement.focus();
      } else throw Error('Unsupported mutation');
    }, request.variant);
    return true;
  }
  if (operation === 'inspect') return page.evaluate(observed => {
    const query = document.querySelector('#query');
    return {value:query.value, selection:[query.selectionStart, query.selectionEnd],
      observed_node:query === observed, disabled:query.disabled, readonly:query.readOnly,
      other:document.querySelector('#other').value, focus:document.activeElement.id, events:window.editEvents.splice(0)};
  }, field);
  if (operation === 'close') {
    await field?.dispose();
    await context.close();
    return {disposed:!browser.contexts().includes(context)};
  }
  throw Error('Unsupported controlled edit scene operation');
}

serveScenes(run);
