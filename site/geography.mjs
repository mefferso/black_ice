import { interstateLines } from './interstate-lines.mjs';

// Geographic context only: the Census linework is generalized for the regional
// view and the FHWA anchors are inventory records, not model sampling sites.
const routeLabelTargets = [
  ['10',30.40,-91.02], ['10',30.11,-90.57], ['10',30.38,-89.25],
  ['12',30.48,-90.59], ['55',30.60,-90.48], ['59',30.85,-89.51],
];
const crossingAnchors = [
  ['Causeway · north approach',30.36399,-90.09405],
  ['Causeway · south approach',30.01832,-90.15446],
  ['Twin Span',30.15321,-89.8556],
  ['Bonnet Carré Spillway',30.07939,-90.4102],
  ['I-55 / US 51 elevated road',30.28123,-90.40106],
  ['Baton Rouge Mississippi River',30.4399,-91.2048],
  ['Crescent City Connection',29.93772,-90.0618],
  ['Pascagoula River I-10',30.438547,-88.550308],
  ['Bay St. Louis US 90',30.319294,-89.322508],
  ['Biloxi Bay US 90',30.411092,-88.841058],
];

function nearestRouteVertex(route, lat, lon) {
  const lines = interstateLines[route] || [];
  let best, distance = Infinity;
  for (const line of lines) {
    for (const [x,y] of line) {
      const d = (y-lat)**2 + ((x-lon)*Math.cos(lat*Math.PI/180))**2;
      if (d < distance) { best = [y,x]; distance = d; }
    }
  }
  return best;
}

export function addGeographicReferences(map) {
  const L = globalThis.L;
  // Context labels stay below forecast markers and are never interactive.
  const pane=map.createPane('geographicReferences');
  pane.style.zIndex='450';
  pane.style.pointerEvents='none';
  const interstates = L.layerGroup([], {
    attribution:'<a href="https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Transportation/MapServer/0">U.S. Census TIGERweb 2026</a>',
  });
  for (const [route, lines] of Object.entries(interstateLines)) {
    const main = ['10','12','55','59'].includes(route);
    for (const line of lines) {
      L.polyline(line.map(([x,y])=>[y,x]), {
        color:'#687c8d',weight:main ? 2 : 1.2,opacity:main ? .65 : .45,interactive:false,
      }).addTo(interstates);
    }
  }
  for (const [route,lat,lon] of routeLabelTargets) {
    const anchor = nearestRouteVertex(route,lat,lon);
    if (anchor) {
      L.tooltip({pane:'geographicReferences',permanent:true,interactive:false,direction:'center',className:'route-reference-label',opacity:1})
        .setLatLng(anchor).setContent('I-'+route).addTo(interstates);
    }
  }
  const crossings = L.layerGroup([], {
    attribution:'<a href="https://www.fhwa.dot.gov/bridge/nbi/nbi_data_2026.cfm">FHWA NBI 2026</a>',
  });
  for (const [name,lat,lon] of crossingAnchors) {
    L.circleMarker([lat,lon],{radius:3,color:'#475866',weight:1.5,fillColor:'#fff',fillOpacity:.95,interactive:false}).addTo(crossings);
    L.tooltip({pane:'geographicReferences',permanent:true,interactive:false,direction:'top',className:'crossing-reference-label',opacity:1})
      .setLatLng([lat,lon]).setContent(name).addTo(crossings);
  }
  interstates.addTo(map);
  return { interstates, crossings };
}
