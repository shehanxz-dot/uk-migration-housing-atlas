/**
 * Lightweight, offline-safe simplified GeoJSON coastline for Great Britain
 * and Northern Ireland (WGS84 lon/lat). Zero external network or tile fetches.
 */

export const UK_LANDMASS_POLYGONS: [number, number][][] = [
  // Great Britain (clockwise / closed ring in lon, lat)
  [
    [-5.71, 50.07], // Land's End
    [-5.21, 49.96], // Lizard
    [-4.15, 50.37], // Plymouth
    [-3.53, 50.45], // Torbay
    [-2.45, 50.56], // Weymouth / Portland
    [-1.58, 50.73], // Solent / Southampton
    [-0.14, 50.82], // Brighton
    [0.58, 50.86],  // Hastings
    [1.31, 51.13],  // Dover
    [1.43, 51.37],  // Margate / Thanet
    [0.72, 51.53],  // Thames Estuary (Southend)
    [1.22, 51.95],  // Harwich
    [1.75, 52.48],  // Lowestoft
    [1.72, 52.66],  // Great Yarmouth
    [0.95, 52.96],  // North Norfolk
    [0.32, 52.88],  // The Wash (East)
    [0.02, 52.98],  // The Wash (West)
    [0.34, 53.35],  // Lincolnshire coast
    [0.14, 53.58],  // Humber mouth
    [-0.08, 54.11], // Flamborough Head
    [-0.61, 54.49], // Whitby
    [-1.16, 54.63], // Teesmouth
    [-1.42, 55.01], // Tynemouth / Newcastle coast
    [-1.65, 55.42], // Alnmouth
    [-2.00, 55.77], // Berwick-upon-Tweed
    [-2.62, 56.06], // Dunbar / East Lothian
    [-3.18, 55.98], // Edinburgh / Firth of Forth
    [-2.78, 56.25], // Fife Ness
    [-2.85, 56.46], // Dundee / Tay
    [-2.08, 57.15], // Aberdeen
    [-1.78, 57.51], // Peterhead
    [-2.00, 57.69], // Fraserburgh
    [-3.32, 57.71], // Moray Firth
    [-4.06, 57.62], // Inverness Firth
    [-3.45, 58.18], // Helmsdale
    [-3.08, 58.64], // John o' Groats / Duncansby Head
    [-3.95, 58.58], // Thurso / North coast
    [-5.00, 58.62], // Cape Wrath
    [-5.35, 58.15], // Ullapool
    [-5.78, 57.58], // Applecross
    [-5.85, 57.01], // Mallaig
    [-6.15, 56.72], // Ardnamurchan
    [-5.55, 56.41], // Oban
    [-5.68, 55.43], // Mull of Kintyre
    [-4.88, 55.95], // Firth of Clyde
    [-4.63, 55.46], // Ayr
    [-5.02, 54.90], // Stranraer / Rhins of Galloway
    [-4.88, 54.64], // Mull of Galloway
    [-3.61, 54.98], // Solway Firth
    [-3.59, 54.55], // Whitehaven
    [-3.22, 54.11], // Barrow-in-Furness
    [-2.88, 54.05], // Morecambe Bay
    [-3.05, 53.81], // Blackpool
    [-3.06, 53.41], // Liverpool / Mersey
    [-3.16, 53.33], // Wirral / Dee
    [-3.84, 53.33], // Llandudno
    [-4.65, 53.31], // Anglesey / Holyhead
    [-4.76, 52.80], // Lleyn Peninsula
    [-4.08, 52.42], // Aberystwyth
    [-5.29, 51.89], // St Davids / Pembrokeshire
    [-5.08, 51.67], // Milford Haven
    [-4.29, 51.56], // Gower / Swansea
    [-3.18, 51.46], // Cardiff
    [-2.66, 51.50], // Severn / Bristol Channel
    [-3.00, 51.28], // Burnham-on-Sea
    [-4.24, 51.19], // North Devon
    [-4.55, 50.83], // Bude
    [-5.08, 50.42], // Newquay
    [-5.71, 50.07], // Back to Land's End
  ],
  // Northern Ireland (closed ring in lon, lat)
  [
    [-7.32, 55.00], // Derry / Lough Foyle
    [-6.95, 55.18], // Magilligan
    [-6.52, 55.21], // Portrush / Causeway
    [-6.15, 55.22], // Fair Head
    [-5.82, 54.85], // Larne
    [-5.92, 54.60], // Belfast Lough
    [-5.48, 54.55], // Ards Peninsula
    [-5.55, 54.30], // Strangford / Lecale
    [-5.90, 54.21], // Newcastle (NI)
    [-6.18, 54.05], // Carlingford Lough
    [-6.65, 54.15], // Armagh border
    [-7.25, 54.18], // Fermanagh South
    [-7.95, 54.28], // Enniskillen / West Fermanagh
    [-8.17, 54.46], // Belleek
    [-7.68, 54.72], // Tyrone West
    [-7.45, 54.85], // Strabane
    [-7.32, 55.00], // Back to Lough Foyle
  ],
  // Isle of Wight (subtle detail)
  [
    [-1.58, 50.67],
    [-1.28, 50.76],
    [-1.07, 50.68],
    [-1.29, 50.58],
    [-1.58, 50.67],
  ],
  // Isle of Skye (subtle detail)
  [
    [-6.50, 57.42],
    [-6.20, 57.68],
    [-5.80, 57.20],
    [-6.15, 57.15],
    [-6.50, 57.42],
  ],
];

export const UK_LANDMASS_GEOJSON: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      properties: { name: "United Kingdom" },
      geometry: {
        type: "MultiPolygon",
        coordinates: UK_LANDMASS_POLYGONS.map((ring) => [ring]),
      },
    },
  ],
};

export const UK_DEFAULT_BOUNDS: [[number, number], [number, number]] = [
  [-8.3, 49.85],
  [2.0, 58.75],
];
