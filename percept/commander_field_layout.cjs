'use strict';

// Both arms reserve the same two spaces before the single label is placed.
async function install(page) {
  const path = '/percept-commander-field.css';
  const css = [
    '.percept-field-form:not([hidden]) {display:grid; grid-template-columns:8.5rem minmax(0,1fr);',
    'column-gap:6px; row-gap:8px; align-items:center}',
    '.percept-field-form .search-input {min-width:0;width:100%;box-sizing:border-box}',
    '.percept-field-form button {grid-column:1/-1;justify-self:start}',
    '.percept-field-slot {display:block;height:20px;line-height:20px}',
    '.percept-field-form .percept-field-slot {text-align:right}',
    '.percept-field-label {font:14px/20px Arial,sans-serif;letter-spacing:normal;',
    'text-transform:none;white-space:nowrap;vertical-align:top;color:#171717}',
  ].join('\n');
  await page.route('**' + path, route => route.fulfill({contentType:'text/css', body:css}));
  await page.addStyleTag({url:new URL(path, page.url()).href});
  await page.evaluate(() => {
    window.perceptPlaceFieldLabel = (field, dialog) => {
      const slot = () => Object.assign(document.createElement('span'), {className:'percept-field-slot'});
      const heading = slot(), beside = slot();
      dialog.querySelector('h2').append(heading);
      field.form.classList.add('percept-field-form');
      field.before(beside);
      const label = Object.assign(document.createElement('span'), {textContent:'Commander search',
        className:'percept-field-label'});
      heading.append(label);
      const rect = ({x,y,width,height}) => ({x,y,width,height});
      return {
        move(variant) {
          if (variant === 'beside') beside.append(label);
        },
        measure() {
          const range = document.createRange();
          range.selectNodeContents(label);
          const r = range.getBoundingClientRect();
          const hit = document.elementFromPoint(r.x + r.width/2, r.y + r.height/2);
          return {text:label.textContent, box:rect(r), field:rect(field.getBoundingClientRect()),
            heading_slot:rect(heading.getBoundingClientRect()), beside_slot:rect(beside.getBoundingClientRect()),
            font_css_px:parseFloat(getComputedStyle(label).fontSize), visible:label.contains(hit),
            location:label.parentNode === heading ? 'heading' : label.parentNode === beside ? 'beside' : null,
            control_order:[...dialog.querySelectorAll('button, input')].map(el => ({
              tag:el.localName, label:el.localName === 'input' ? el.placeholder : el.innerText.trim(),
              tab_index:el.tabIndex, disabled:el.disabled}))};
        },
      };
    };
  });
}

function correctPlacement(label, declared) {
  if (!label || label.location !== declared || label.text !== 'Commander search'
      || !label.visible || label.font_css_px !== 14 || !label.control_order.length) return false;
  const {box, field, heading_slot, beside_slot} = label;
  const slot = declared === 'heading' ? heading_slot : beside_slot;
  const inSlot = box.width > 0 && box.height > 0 && box.x >= slot.x && box.y >= slot.y
    && box.x + box.width <= slot.x + slot.width + 0.01 && box.y + box.height <= slot.y + slot.height + 0.01;
  if (declared === 'heading') return inSlot && box.y + box.height < field.y - 32;
  return inSlot && Math.abs(field.x - box.x - box.width - 6) < 1
    && Math.abs((field.y + field.height/2) - (box.y + box.height/2)) <= 2;
}

function typedIntoSearch(steps) {
  return steps.some(step => step.chord === 'type_text' && step.text === 'Marwyn' && step.dispatched
    && step.before.focus === 'search' && step.before.search_value === ''
    && step.after.focus === 'search' && step.after.search_value === 'Marwyn'
    && ['beforeinput','input'].every(type => step.events.some(e => e.type === type && e.trusted && e.focused
      && e.target === 'search' && e.input_type === 'insertText' && e.data === 'Marwyn'
      && e.value === (type === 'input' ? 'Marwyn' : ''))));
}

module.exports = {install, correctPlacement, typedIntoSearch};
