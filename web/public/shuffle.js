'use strict';

const $ = (selector) => document.querySelector(selector);
// Width of a signature when first placed, as a share of the page
const SIGNATURE_WIDTH = 0.28;

let file = null; // What the server knows about the open document
let order = []; // The pages as they will be saved: which page, how far turned, and whether ticked
let stamp = 0; // Bumped on every change so page pictures are fetched afresh
let viewing = null; // The page number open in the viewer
let signature = null; // A drawn signature waiting to be placed
let editing = null; // The page and line being reworded
let toastTimer;

function toast(message) {
  // A message has to sit inside the open dialog, or the dialog would cover it
  const host = document.querySelector('dialog[open]') || document.body;
  const box = $('#toast');
  host.append(box);
  box.textContent = message;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), 4000);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const size = (bytes) => (bytes > 1_048_576 ? `${(bytes / 1_048_576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`);
const picture = (number, width) => `/api/documents/${file.id}/pages/${number}.png?width=${width}&v=${stamp}`;

async function api(path, { method = 'GET', json, body } = {}) {
  const options = { method, body };
  if (json !== undefined) {
    options.body = JSON.stringify(json);
    options.headers = { 'Content-Type': 'application/json' };
  }
  const response = await fetch(`/api/documents${path}`, options);
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    throw new Error(problem?.error || 'Shuffle is not answering. Try again shortly.');
  }
  return response.headers.get('content-type').includes('json') ? response.json() : response.blob();
}

/** Run an action and show any problem as a message. */
const attempt = (action) => action().catch((error) => toast(error.message));

/** Take in the server's description after a change. */
function accept(next) {
  const known = file?.id === next.id ? file.pages.length : 0;
  file = next;
  stamp += 1;
  if (known === 0) order = [];
  // Undo can remove pages, and adding a file brings new ones
  order = order.filter((entry) => entry.page < next.pages.length);
  for (let page = known; page < next.pages.length; page += 1) order.push({ page, rotate: 0, ticked: false });
  render();
  if (viewing !== null) attempt(showPage);
}

async function addFiles(files) {
  for (const upload of files) {
    if (upload.size > 20 * 1024 * 1024) throw new Error(`${upload.name} is over 20 MB.`);
    accept(await api(file ? `/${file.id}/files` : '', { method: 'POST', body: upload }));
  }
}

function card(entry, position) {
  const item = element('li');
  item.entry = entry;

  const thumb = element('button', 'thumb');
  thumb.setAttribute('aria-label', `Open page ${position + 1}`);
  const image = element('img');
  image.src = picture(entry.page, 300);
  image.alt = '';
  image.draggable = false;
  image.style.rotate = `${entry.rotate}deg`;
  thumb.append(image);
  thumb.addEventListener('click', () => {
    viewing = entry.page;
    $('#viewer').showModal();
    attempt(showPage);
  });

  const bar = element('div', 'card-bar');
  const tick = element('input');
  tick.type = 'checkbox';
  tick.checked = entry.ticked;
  tick.setAttribute('aria-label', `Tick page ${position + 1}`);
  tick.addEventListener('change', () => {
    entry.ticked = tick.checked;
    $('#extract').hidden = !order.some((each) => each.ticked);
  });

  const button = (label, name, action) => {
    const node = element('button', '', label);
    node.setAttribute('aria-label', `${name} page ${position + 1}`);
    node.addEventListener('click', action);
    return node;
  };
  bar.append(
    tick,
    element('span', '', String(position + 1)),
    button('↻', 'Turn', () => {
      entry.rotate = (entry.rotate + 90) % 360;
      image.style.rotate = `${entry.rotate}deg`;
    }),
    button('×', 'Remove', () => {
      if (order.length === 1) return toast('A PDF needs at least one page.');
      order = order.filter((each) => each !== entry);
      render();
    }),
  );
  item.append(thumb, bar);
  return item;
}

function render() {
  $('#home').hidden = true;
  $('#editor').hidden = false;
  $('#forget').hidden = false;
  $('#pages').replaceChildren(...order.map(card));
  $('#summary').textContent = `${order.length} ${order.length === 1 ? 'page' : 'pages'}, ${size(file.bytes)}`;
  $('#undo').disabled = $('#viewer-undo').disabled = !file.canUndo;
  $('#extract').hidden = !order.some((entry) => entry.ticked);
}

/** Show one page large, with a box over every line that can be edited. */
async function showPage() {
  if (viewing === null || viewing >= file.pages.length) return $('#viewer').close();
  const number = viewing;
  closeEditor();
  $('#sheet-image').src = picture(number, 1100);
  $('#viewer-title').textContent = `Page ${order.findIndex((entry) => entry.page === number) + 1}`;
  $('#sheet').classList.toggle('placing', Boolean(signature));
  $('#lines').replaceChildren();
  const lines = await api(`/${file.id}/pages/${number}/lines`);
  if (number !== viewing) return;
  $('#viewer-hint').textContent = signature
    ? 'Tap where your signature should go.'
    : lines.length
      ? 'Tap a line to change its words, then press Save.'
      : 'No editable text on this page. A scanned page is a picture, so it can only be signed.';
  $('#lines').replaceChildren(
    ...lines.map((line) => {
      const box = element('button', 'line');
      box.setAttribute('aria-label', `Edit: ${line.text}`);
      for (const side of ['left', 'top', 'width', 'height']) box.style[side] = `${line[side] * 100}%`;
      box.addEventListener('click', () => editLine(number, line, box));
      return box;
    }),
  );
}

/** Put the chosen line's wording in the editing bar and mark it on the page. */
function editLine(number, line, box) {
  closeEditor();
  editing = { number, line: line.line };
  box.classList.add('chosen');
  $('#edit').hidden = false;
  $('#edit-text').value = line.text;
  $('#edit-text').focus({ preventScroll: true });
}

function closeEditor() {
  editing = null;
  $('.chosen')?.classList.remove('chosen');
  $('#edit-text').blur();
  $('#edit').hidden = true;
}

async function saveLine() {
  if (!editing) return;
  const { number, line } = editing;
  $('#edit-save').disabled = true;
  try {
    const next = await api(`/${file.id}/pages/${number}/lines`, { method: 'PUT', json: { line, text: $('#edit-text').value } });
    closeEditor();
    accept(next);
    toast('Saved.');
  } finally {
    $('#edit-save').disabled = false;
  }
}

async function download(entries, button) {
  button.disabled = true;
  try {
    const blob = await api(`/${file.id}/export`, {
      method: 'POST',
      json: {
        pages: entries.map(({ page, rotate }) => ({ page, rotate })),
        watermark: $('#watermark').value,
        page_numbers: $('#numbers').checked,
        compression: $('#compression').value || null,
      },
    });
    const link = element('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'shuffled.pdf';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
    $('#result').textContent = `Downloaded: ${size(blob.size)} (the working file was ${size(file.bytes)}).`;
  } finally {
    button.disabled = false;
  }
}

// Signature drawing
const pad = $('#pad');
const ink = pad.getContext('2d');
let drawing = false;
let drawn = false;

function padPoint(event) {
  const area = pad.getBoundingClientRect();
  return [((event.clientX - area.left) / area.width) * pad.width, ((event.clientY - area.top) / area.height) * pad.height];
}
pad.addEventListener('pointerdown', (event) => {
  drawing = true;
  pad.setPointerCapture(event.pointerId);
  ink.lineWidth = 4;
  ink.lineCap = ink.lineJoin = 'round';
  ink.strokeStyle = '#1b2a8a';
  ink.beginPath();
  ink.moveTo(...padPoint(event));
});
pad.addEventListener('pointermove', (event) => {
  if (!drawing) return;
  ink.lineTo(...padPoint(event));
  ink.stroke();
  drawn = true;
});
pad.addEventListener('pointerup', () => (drawing = false));
function clearPad() {
  ink.clearRect(0, 0, pad.width, pad.height);
  drawn = false;
}

$('#sign').addEventListener('click', () => {
  clearPad();
  $('#signing').showModal();
});
$('#clear').addEventListener('click', clearPad);
$('#cancel-sign').addEventListener('click', () => $('#signing').close());
$('#use').addEventListener('click', () => {
  if (!drawn) return toast('Draw your signature first.');
  signature = pad.toDataURL('image/png');
  $('#signing').close();
  attempt(showPage);
});
$('#sheet').addEventListener('click', (event) => {
  if (!signature) return;
  const area = $('#sheet').getBoundingClientRect();
  const json = {
    image: signature,
    x: (event.clientX - area.left) / area.width,
    y: (event.clientY - area.top) / area.height,
    width: SIGNATURE_WIDTH,
  };
  signature = null;
  attempt(async () => accept(await api(`/${file.id}/pages/${viewing}/picture`, { method: 'POST', json })));
});

const undo = () => attempt(async () => accept(await api(`/${file.id}/undo`, { method: 'POST' })));
$('#undo').addEventListener('click', undo);
$('#viewer-undo').addEventListener('click', undo);
$('#close').addEventListener('click', () => $('#viewer').close());
$('#viewer').addEventListener('close', () => {
  viewing = null;
  signature = null;
  closeEditor();
});
$('#edit').addEventListener('submit', (event) => {
  event.preventDefault();
  attempt(saveLine);
});
$('#edit-cancel').addEventListener('click', closeEditor);
$('#edit-text').addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  // Keeps Escape from closing the whole page view
  event.preventDefault();
  closeEditor();
});
$('#download').addEventListener('click', (event) => attempt(() => download(order, event.target)));
$('#extract').addEventListener('click', (event) => attempt(() => download(order.filter((entry) => entry.ticked), event.target)));
$('#forget').addEventListener('click', () => {
  if (!confirm('Delete this document? Anything not downloaded is lost.')) return;
  attempt(async () => {
    await api(`/${file.id}`, { method: 'DELETE' });
    location.reload();
  });
});
$('#files').addEventListener('change', (event) => {
  const chosen = [...event.target.files];
  event.target.value = '';
  attempt(() => addFiles(chosen));
});
document.addEventListener('dragover', (event) => event.preventDefault());
document.addEventListener('drop', (event) => {
  event.preventDefault();
  if (event.dataTransfer.files.length) attempt(() => addFiles([...event.dataTransfer.files]));
});

// Dragging cards changes the saved order. A short hold on touch screens lets the page still scroll
new Sortable($('#pages'), {
  animation: 180,
  delay: 150,
  delayOnTouchOnly: true,
  onEnd: () => {
    order = [...$('#pages').children].map((item) => item.entry);
    render();
  },
});
