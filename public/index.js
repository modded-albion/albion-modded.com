import { registerAmCode } from './components/am-code/am-code.js';
import { registerAmToc } from './components/am-toc/am-toc.js';
import { registerAmFilter } from './components/am-filter/am-filter.js';
import { registerAmReleases } from './components/am-releases/am-releases.js';

const app = () => {
  registerAmCode();
  registerAmToc();
  registerAmReleases();
  registerAmFilter();
};

document.addEventListener('DOMContentLoaded', app);
