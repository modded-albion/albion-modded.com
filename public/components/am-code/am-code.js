// <am-code label="file name"> wraps one <pre> and adds a bar with the label and a copy button.
// With no JavaScript the <pre> shows as it is.
class AmCode extends HTMLElement {
  #bar;

  connectedCallback() {
    if (this.#bar) {
      return;
    }
    this.#bar = document.createElement('div');
    this.#bar.className = 'am-code-bar';
    const label = document.createElement('span');
    label.textContent = this.getAttribute('label') ?? '';
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Copy';
    button.addEventListener('click', () => this.#copy(button));
    this.#bar.append(label, button);
    this.prepend(this.#bar);
  }

  async #copy(button) {
    const text = this.querySelector('pre')?.innerText ?? '';
    try {
      await navigator.clipboard.writeText(text.replace(/\n$/, ''));
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Select the text and copy it';
    }
    setTimeout(() => { button.textContent = 'Copy'; }, 1800);
  }
}

export const registerAmCode = () => customElements.define('am-code', AmCode);
