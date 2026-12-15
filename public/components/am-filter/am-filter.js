// <am-filter for="list-or-table-id" placeholder="..."> adds a search field that hides the list items or table rows
// that do not contain the text. With no JavaScript the whole list shows.
class AmFilter extends HTMLElement {
  #input;

  connectedCallback() {
    if (this.#input) {
      return;
    }
    const target = document.getElementById(this.getAttribute('for'));
    if (!target) {
      return;
    }
    const label = document.createElement('label');
    const text = document.createElement('span');
    text.className = 'visually-hidden';
    text.textContent = this.getAttribute('placeholder') ?? 'Filter';
    this.#input = document.createElement('input');
    this.#input.type = 'search';
    this.#input.placeholder = this.getAttribute('placeholder') ?? 'Filter';
    const count = document.createElement('span');
    count.className = 'am-filter-count';
    count.setAttribute('aria-live', 'polite');
    label.append(text, this.#input);
    this.append(label, count);
    const items = () => [...target.querySelectorAll(':scope > li, :scope > tbody > tr')];
    this.#input.addEventListener('input', () => {
      const words = this.#input.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const item of items()) {
        const match = words.every((word) => item.textContent.toLowerCase().includes(word));
        item.hidden = !match;
        shown += match ? 1 : 0;
      }
      count.textContent = words.length ? `${shown} found` : '';
    });
  }
}

export const registerAmFilter = () => customElements.define('am-filter', AmFilter);
