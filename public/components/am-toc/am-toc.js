// <am-toc for="article-id"> lists the h2 and h3 headings of the article ("On this page"), and marks the heading that
// is on the screen. The headings must have an id (tools/site.py gives one to each).
class AmToc extends HTMLElement {
  #observer;

  connectedCallback() {
    if (this.#observer) {
      return;
    }
    const article = document.getElementById(this.getAttribute('for'));
    const headings = [...(article?.querySelectorAll('h2[id], h3[id]') ?? [])];
    if (headings.length < 2) {
      this.hidden = true;
      return;
    }
    const title = document.createElement('p');
    title.className = 'am-toc-title';
    title.textContent = 'On this page';
    const list = document.createElement('ol');
    const links = new Map();
    for (const heading of headings) {
      const item = document.createElement('li');
      item.className = heading.localName;
      const link = document.createElement('a');
      link.href = `#${heading.id}`;
      // The text of the heading, without the anchor link that site.py adds.
      link.textContent = [...heading.childNodes]
        .filter((node) => !(node.classList?.contains('heading-anchor')))
        .map((node) => node.textContent)
        .join('')
        .trim();
      item.append(link);
      list.append(item);
      links.set(heading, link);
    }
    this.append(title, list);
    this.#observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          for (const link of links.values()) {
            link.removeAttribute('aria-current');
          }
          links.get(entry.target)?.setAttribute('aria-current', 'true');
        }
      }
    }, { rootMargin: '0px 0px -70% 0px' });
    headings.forEach((heading) => this.#observer.observe(heading));
  }

  disconnectedCallback() {
    this.#observer?.disconnect();
    this.#observer = undefined;
    this.replaceChildren();
  }
}

export const registerAmToc = () => customElements.define('am-toc', AmToc);
