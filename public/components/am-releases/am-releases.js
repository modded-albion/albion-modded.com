// <am-releases repo="owner/name"> shows the files of the newest GitHub release of the repository. The element keeps its
// children (a link to the releases page) as the text that shows with no JavaScript or when GitHub does not answer.
const cache = new Map();

const latestRelease = (repo) => {
  if (!cache.has(repo)) {
    cache.set(repo, fetch(`https://api.github.com/repos/${repo}/releases/latest`, {
      headers: { Accept: 'application/vnd.github+json' },
    }).then((response) => {
      if (response.status === 404) {
        return null; // The repository has no release yet.
      }
      if (!response.ok) {
        throw new Error(`GitHub answered ${response.status}`);
      }
      return response.json();
    }));
  }
  return cache.get(repo);
};

const megabytes = (bytes) => `${(bytes / 1048576).toFixed(bytes < 1048576 ? 2 : 1)} MB`;

class AmReleases extends HTMLElement {
  #started = false;

  connectedCallback() {
    if (this.#started) {
      return;
    }
    this.#started = true;
    const repo = this.getAttribute('repo');
    latestRelease(repo).then((release) => this.#show(repo, release), () => {});
  }

  #show(repo, release) {
    const box = document.createElement('div');
    box.className = 'am-releases-box';
    if (!release) {
      const text = document.createElement('p');
      text.className = 'am-releases-none';
      text.textContent = 'No release yet. Build it from the source, or watch the repository for the first release.';
      box.append(text);
      this.replaceChildren(box);
      return;
    }
    const head = document.createElement('p');
    head.className = 'am-releases-head';
    const name = document.createElement('a');
    name.href = release.html_url;
    name.textContent = release.name || release.tag_name;
    const date = document.createElement('time');
    date.dateTime = release.published_at;
    date.textContent = new Date(release.published_at).toLocaleDateString(undefined, { dateStyle: 'medium' });
    head.append(name, ' · ', date);
    const list = document.createElement('ul');
    for (const asset of release.assets) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.className = 'button';
      link.href = asset.browser_download_url;
      link.textContent = asset.name;
      const size = document.createElement('span');
      size.className = 'am-releases-size';
      size.textContent = megabytes(asset.size);
      item.append(link, size);
      list.append(item);
    }
    box.append(head, list);
    this.replaceChildren(box);
  }
}

export const registerAmReleases = () => customElements.define('am-releases', AmReleases);
