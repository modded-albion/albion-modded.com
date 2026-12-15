import { registerAmCode } from './components/am-code/am-code.js';
import { registerAmToc } from './components/am-toc/am-toc.js';
import { registerAmReleases } from './components/am-releases/am-releases.js';

const app = () => {
  registerAmCode();
  registerAmToc();
  registerAmReleases();
};

document.addEventListener('DOMContentLoaded', app);
