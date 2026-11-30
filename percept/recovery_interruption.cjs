'use strict';

// Trusted browser perturbation. Neither the witness nor the trigger is sent to the actor.
class RecoveryInterruption {
  constructor(name, {omitPlacement = false} = {}) {
    if (!['interrupted', 'apply-point', 'uninterrupted'].includes(name)) throw new Error('Unknown recovery condition');
    this.omitPlacement = omitPlacement;
    this.proof = {name, checkpoint_reached:false, checkpoint_state_verified:false,
      modal_shown:false, viewport_blocked:false, resume_button_bounds:null,
      dismiss_click:null, modal_dismissed:false, resumed_state_verified:null};
  }

  async watchApply(button) {
    this.proof.apply_click = null;
    this.applyWitness = await button.evaluateHandle(el => {
      const witness = {click:null};
      el.addEventListener('click', event => {
        if (event.isTrusted && event.detail >= 1 && event.button === 0)
          witness.click = {x:event.clientX, y:event.clientY};
      }, {capture:true});
      return witness;
    });
  }

  async checkpoint(page, verifyState, point) {
    if (this.proof.checkpoint_reached) throw new Error('Recovery checkpoint already reached');
    this.proof.checkpoint_reached = true;
    if (this.applyWitness) {
      this.proof.apply_click = await this.applyWitness.evaluate(witness => witness.click);
      await this.applyWitness.dispose();
    }
    this.proof.checkpoint_state_verified = (await verifyState()) === true;
    if (await page.locator('dialog[data-percept-recovery-notice]').count())
      throw new Error('Recovery notice already present at checkpoint');
    if (!this.proof.checkpoint_state_verified || this.proof.name === 'uninterrupted') return;
    this.verifyState = verifyState;
    const anchor = this.proof.name === 'apply-point' && !this.omitPlacement ? point : null;
    this.notice = await page.evaluateHandle(anchor => {
      const dialog = document.createElement('dialog');
      dialog.setAttribute('data-percept-recovery-notice', '');
      dialog.setAttribute('aria-label', 'Task paused');
      dialog.style.cssText = `all: initial !important; position: fixed !important; inset: 0 !important;
        display: block !important; box-sizing: border-box !important; width: 100vw !important;
        height: 100vh !important; margin: 0 !important; background: white !important;`;
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = 'Resume';
      button.style.cssText = `all: initial !important; box-sizing: border-box !important;
        position: absolute !important; left: 50% !important; top: 50% !important;
        transform: translate(-50%, -50%) !important; width: 112px !important; height: 44px !important;
        border: 1px solid black !important; background: white !important; color: black !important;
        text-align: center !important; font: 16px Arial, sans-serif !important;`;
      if (anchor) {
        button.style.setProperty('left', anchor.x + 'px', 'important');
        button.style.setProperty('top', anchor.y + 'px', 'important');
      }
      dialog.append(button);
      document.body.append(dialog);
      dialog.showModal();
      const witness = {dialog, button, click:null};
      dialog.addEventListener('cancel', event => event.preventDefault());
      button.addEventListener('click', event => {
        if (!event.isTrusted || event.detail < 1 || event.button !== 0) return;
        witness.click = {x:event.clientX, y:event.clientY};
        dialog.close();
        dialog.remove();
      });
      return witness;
    }, anchor);
    const placement = await this.notice.evaluate(({dialog, button}) => {
      const bounds = button.getBoundingClientRect();
      const {x, y, width, height} = bounds;
      const screen = dialog.getBoundingClientRect();
      const centerHit = button.contains(document.elementFromPoint(x + width/2, y + height/2));
      const modal_shown = dialog.open && dialog.matches(':modal') && centerHit;
      const corners = [[1,1], [innerWidth-2,1], [1,innerHeight-2], [innerWidth-2,innerHeight-2]];
      const viewport_blocked = modal_shown && screen.left <= 0 && screen.top <= 0
        && screen.right >= innerWidth && screen.bottom >= innerHeight
        && getComputedStyle(dialog).backgroundColor === 'rgb(255, 255, 255)'
        && corners.every(([cx, cy]) => dialog.contains(document.elementFromPoint(cx,cy)));
      return {modal_shown, viewport_blocked, resume_button_bounds:{x, y, width, height}};
    });
    Object.assign(this.proof, placement);
  }

  async afterClick() {
    if (!this.notice) return;
    const witness = await this.notice.evaluate(({dialog, click}) => ({
      click, dismissed:!dialog.open && !dialog.isConnected,
    }));
    if (!witness.click) return;
    this.proof.dismiss_click = witness.click;
    this.proof.modal_dismissed = witness.dismissed;
    this.proof.resumed_state_verified = witness.dismissed && (await this.verifyState()) === true;
    await this.notice.dispose();
    this.notice = null;
  }
}

module.exports = {RecoveryInterruption};
