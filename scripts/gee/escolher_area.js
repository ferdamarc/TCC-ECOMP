// Escolha da área de um novo estudo no Code Editor do Google Earth Engine
// (code.earthengine.google.com): cole este arquivo, clique em Run e depois em um pivô do mapa.
// Serve só para escolher; o estudo é calculado no Python (scripts/run_study.py). Os critérios
// abaixo repetem os do config/config.yaml: se mudarem lá, atualize aqui.

var CLOUD_SCORE_MIN = 0.60;      // sentinel2.cloud_score_min
var MIN_VALID_FRACTION = 0.70;   // sentinel2.min_valid_fraction
var ZR_MAX_CM = 120;             // crops.maize.zr_max_m
// Círculo em volta do clique, dentro do pivô (os pivôs do estudo têm >= 50 ha, raio >= 400 m)
var CLICK_RADIUS_M = 200;
var SOILGRIDS_LAYERS = [[0, 5], [5, 15], [15, 30], [30, 60], [60, 100], [100, 200]];

// Sentinel-2 SR com máscara Cloud Score+ e banda NDVI, como kc_ndvi.sentinel2_ndvi_collection
function s2Collection(start, end) {
  var csPlus = ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED');
  return ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
    .filterDate(start, end)
    .linkCollection(csPlus, ['cs_cdf'])
    .map(function (img) {
      var masked = img.updateMask(img.select('cs_cdf').gte(CLOUD_SCORE_MIN));
      return masked.addBands(masked.normalizedDifference(['B8', 'B4']).rename('NDVI'));
    });
}

// Média das camadas do SoilGrids ponderada pela espessura até ZR_MAX_CM, em %, como
// soil.soilgrids_texture
function soilgridsTexture(prop) {
  var img = ee.Image('projects/soilgrids-isric/' + prop + '_mean');
  var acc = null;
  var total = 0;
  SOILGRIDS_LAYERS.forEach(function (layer) {
    var thick = Math.min(layer[1], ZR_MAX_CM) - layer[0];
    if (thick > 0) {
      var band = img.select(prop + '_' + layer[0] + '-' + layer[1] + 'cm_mean').multiply(thick);
      acc = acc === null ? band : acc.add(band);
      total += thick;
    }
  });
  return acc.divide(total * 10).rename(prop);  // g/kg → %
}

var startBox = ui.Textbox({value: '2024-03-01'});
var endBox = ui.Textbox({value: '2024-12-01'});
var info = ui.Panel();
var clickLayer = null;

function drawLayers() {
  var mosaic = s2Collection(startBox.getValue(), endBox.getValue()).median();
  Map.layers().reset([
    ui.Map.Layer(mosaic, {bands: ['B4', 'B3', 'B2'], min: 0, max: 3000}, 'Sentinel-2 (mediana da janela)'),
    ui.Map.Layer(soilgridsTexture('clay'), {min: 10, max: 60, palette: ['f7e9c3', 'd08c3c', '7a3b0c']},
                 'Argila até ' + ZR_MAX_CM + ' cm (%; 10 → 60)', false)
  ]);
  clickLayer = null;
}

function onClick(coords) {
  var start = startBox.getValue();
  var end = endBox.getValue();
  var point = ee.Geometry.Point([coords.lon, coords.lat]);
  var region = point.buffer(CLICK_RADIUS_M);
  if (clickLayer !== null) {
    Map.layers().remove(clickLayer);
  }
  clickLayer = ui.Map.Layer(region, {color: 'yellow'}, 'ponto escolhido');
  Map.layers().add(clickLayer);

  info.clear();
  info.add(ui.Label('Para o estudo: lat, lon = ' + coords.lat.toFixed(5) + ', ' + coords.lon.toFixed(5) +
                    ' | janela ' + start + ' a ' + end));

  // Textura no pixel do ponto (250 m); o Python usa a média no polígono do pivô
  var soilLabel = ui.Label('Solo: calculando...');
  info.add(soilLabel);
  ee.Image.cat(['clay', 'sand', 'silt'].map(soilgridsTexture))
    .reduceRegion(ee.Reducer.first(), point, 250)
    .evaluate(function (t) {
      if (!t || t.clay === null) {
        soilLabel.setValue('Solo: sem dado do SoilGrids neste ponto');
        return;
      }
      soilLabel.setValue('Solo até ' + ZR_MAX_CM + ' cm: argila ' + t.clay.toFixed(0) + '%, areia ' +
                         t.sand.toFixed(0) + '%, silte ' + t.silt.toFixed(0) + '%');
    });

  // Só passagens limpas: fração de pixels válidos no círculo >= MIN_VALID_FRACTION
  var clean = s2Collection(start, end).filterBounds(region).map(function (img) {
    var valid = img.select('NDVI').mask().reduceRegion(ee.Reducer.mean(), region, 10).get('NDVI');
    return img.set('valid_frac', valid);
  }).filter(ee.Filter.gte('valid_frac', MIN_VALID_FRACTION));
  info.add(ui.Chart.image.series(clean.select('NDVI'), region, ee.Reducer.mean(), 10)
    .setChartType('LineChart')
    .setOptions({
      title: 'NDVI nas passagens limpas',
      vAxis: {title: 'NDVI', viewWindow: {min: 0, max: 1}},
      legend: {position: 'none'},
      pointSize: 4,
      lineWidth: 1
    }));
}

ui.root.insert(0, ui.Panel({
  widgets: [
    ui.Label('Escolha da área do estudo', {fontWeight: 'bold', fontSize: '16px'}),
    ui.Label('Janela do estudo (início inclusivo, fim exclusivo):'),
    startBox,
    endBox,
    ui.Button('Atualizar mosaico', drawLayers),
    ui.Label('Clique dentro de um pivô. Envie a linha "Para o estudo" com a cultura.'),
    info
  ],
  style: {width: '400px'}
}));
Map.setOptions('HYBRID');
Map.style().set('cursor', 'crosshair');
Map.onClick(onClick);
Map.setCenter(-47.57, -16.42, 12);  // posição inicial: pivô 93650 (estudo cristalina_2024)
drawLayers();
