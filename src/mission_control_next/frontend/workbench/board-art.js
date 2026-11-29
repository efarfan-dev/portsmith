/* Draws dot patterns, plates, and other build-board art in Workbench. */
// Dot patterns and object plates from the selected Workbench instrument.
const letters={
  ' ': Array(7).fill('00000'),
    C:['01111','10000','10000','10000','10000','10000','01111'],O:['01110','10001','10001','10001','10001','10001','01110'],
    M:['10001','11011','10101','10101','10001','10001','10001'],P:['11110','10001','10001','11110','10000','10000','10000'],
    I:['11111','00100','00100','00100','00100','00100','11111'],L:['10000','10000','10000','10000','10000','10000','11111'],
    N:['10001','11001','11001','10101','10011','10011','10001'],G:['01111','10000','10000','10111','10001','10001','01110'],
    K:['10001','10010','10100','11000','10100','10010','10001'],B:['11110','10001','10001','11110','10001','10001','11110'],
    U:['10001','10001','10001','10001','10001','10001','01110'],T:['11111','00100','00100','00100','00100','00100','00100'],
  A: ['01110', '10001', '10001', '11111', '10001', '10001', '10001'],
  D: ['11110', '10001', '10001', '10001', '10001', '10001', '11110'],
  E: ['11111', '10000', '10000', '11110', '10000', '10000', '11111'],
  F: ['11111', '10000', '10000', '11110', '10000', '10000', '10000'],
  H: ['10001', '10001', '10001', '11111', '10001', '10001', '10001'],
  Q: ['01110', '10001', '10001', '10001', '10101', '10010', '01101'],
  R: ['11110', '10001', '10001', '11110', '10100', '10010', '10001'],
  S: ['01111', '10000', '10000', '01110', '00001', '00001', '11110'],
  W: ['10001', '10001', '10001', '10101', '10101', '10101', '01010'],
  X: ['10001', '10001', '01010', '00100', '01010', '10001', '10001'],
  V: ['10001', '10001', '10001', '10001', '10001', '01010', '00100'],
  Y: ['10001', '10001', '01010', '00100', '00100', '00100', '00100']
};

const svgNS = "http://www.w3.org/2000/svg";
function artwork(viewBox) {
  const svg = document.createElementNS(svgNS,"svg");
  svg.setAttribute("viewBox",viewBox);
  svg.setAttribute("aria-hidden","true");
  svg.setAttribute("focusable","false");
  return svg;
}

export function matrixWord(text) {
  const word = text.toUpperCase();
  if (!word || [...word].some(c => !letters[c])) return null;
  const svg = artwork("0 0 " + (word.length*6-1) + " 7");
  let dots = "";
  [...word].forEach((c,i) => letters[c].forEach((row,y) => {
    for (let x=0; x<row.length; x++) {
      if (row[x]==="1") dots += '<circle cx="'+(i*6+x+.5)+'" cy="'+(y+.5)+'" r=".4"/>';
    }
  }));
  svg.innerHTML = dots;
  return svg;
}

export function objectStack(filled, selected, depth = 4) {
  const svg = artwork("0 0 40 36");
  let paths = "";
  for (let i=0; i<depth; i++) {
    const y = 17 + (depth-1)*3 - i*6;
    const solid = selected === undefined ? i < filled : depth-1-i === selected;
    paths += '<path d="M2 '+y+'l18 -6.5 18 6.5 -18 6.5Z" fill="var(--board-'+(solid?'metal':'base')+')" stroke="var(--board-'+(solid?'hi':'wire')+')"'+(solid?'':' stroke-dasharray="2 2"')+'/>';
    if (solid) paths += '<path d="M2 '+y+'l18 6.5 18 -6.5v2.1L20 '+(y+8.6)+' 2 '+(y+2.1)+'Z" fill="var(--board-wire)"/>';
  }
  svg.innerHTML = paths;
  return svg;
}
