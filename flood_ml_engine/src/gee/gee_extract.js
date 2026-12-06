// Google Earth Engine extraction for MCG waterlogging hotspots (131 hotspots whose coordinates are usable)
// Paste into https://code.earthengine.google.com and click Run, then run the export task in the Tasks tab.
// Output: gee_features.csv, which you merge with: python3 enrich.py hotspots_clean.csv hotspots_enriched.csv --gee gee_features.csv
// Hotspots with missing or uncertain coordinates are deliberately left out (see geo_coord_status).

var pts = ee.FeatureCollection([
  ee.Feature(ee.Geometry.Point([77.102205, 28.488572]), {hotspot_id: 1}),
  ee.Feature(ee.Geometry.Point([77.099612, 28.48003]), {hotspot_id: 2}),
  ee.Feature(ee.Geometry.Point([77.094202, 28.479154]), {hotspot_id: 3}),
  ee.Feature(ee.Geometry.Point([77.058738, 28.492295]), {hotspot_id: 6}),
  ee.Feature(ee.Geometry.Point([77.064395, 28.487753]), {hotspot_id: 9}),
  ee.Feature(ee.Geometry.Point([77.067002, 28.501758]), {hotspot_id: 10}),
  ee.Feature(ee.Geometry.Point([77.067662, 28.512149]), {hotspot_id: 11}),
  ee.Feature(ee.Geometry.Point([77.061334, 28.50193]), {hotspot_id: 12}),
  ee.Feature(ee.Geometry.Point([77.066475, 28.508526]), {hotspot_id: 13}),
  ee.Feature(ee.Geometry.Point([77.03767, 28.504993]), {hotspot_id: 14}),
  ee.Feature(ee.Geometry.Point([77.019745, 28.49628333]), {hotspot_id: 15}),
  ee.Feature(ee.Geometry.Point([77.031295, 28.51115333]), {hotspot_id: 16}),
  ee.Feature(ee.Geometry.Point([77.04226, 28.510931]), {hotspot_id: 17}),
  ee.Feature(ee.Geometry.Point([76.955926, 28.471652]), {hotspot_id: 19}),
  ee.Feature(ee.Geometry.Point([76.9809216, 28.459073]), {hotspot_id: 20}),
  ee.Feature(ee.Geometry.Point([76.9857277, 28.4682883]), {hotspot_id: 21}),
  ee.Feature(ee.Geometry.Point([76.992743, 28.478685]), {hotspot_id: 22}),
  ee.Feature(ee.Geometry.Point([76.9955748, 28.4706201]), {hotspot_id: 23}),
  ee.Feature(ee.Geometry.Point([76.995089, 28.4694946]), {hotspot_id: 24}),
  ee.Feature(ee.Geometry.Point([76.9951976, 28.4690379]), {hotspot_id: 25}),
  ee.Feature(ee.Geometry.Point([76.9957591, 28.4686879]), {hotspot_id: 26}),
  ee.Feature(ee.Geometry.Point([76.991622, 28.446052]), {hotspot_id: 27}),
  ee.Feature(ee.Geometry.Point([76.995829, 28.451613]), {hotspot_id: 28}),
  ee.Feature(ee.Geometry.Point([77.004263, 28.452512]), {hotspot_id: 29}),
  ee.Feature(ee.Geometry.Point([77.005661, 28.43887]), {hotspot_id: 30}),
  ee.Feature(ee.Geometry.Point([76.99975, 28.444206]), {hotspot_id: 31}),
  ee.Feature(ee.Geometry.Point([77.006008, 28.449098]), {hotspot_id: 32}),
  ee.Feature(ee.Geometry.Point([77.025965, 28.447337]), {hotspot_id: 33}),
  ee.Feature(ee.Geometry.Point([77.018624, 28.439266]), {hotspot_id: 34}),
  ee.Feature(ee.Geometry.Point([77.018813, 28.44302]), {hotspot_id: 35}),
  ee.Feature(ee.Geometry.Point([77.0528011, 28.430144]), {hotspot_id: 36}),
  ee.Feature(ee.Geometry.Point([77.035729, 28.43708]), {hotspot_id: 37}),
  ee.Feature(ee.Geometry.Point([77.052353, 28.43807]), {hotspot_id: 38}),
  ee.Feature(ee.Geometry.Point([77.054377, 28.440466]), {hotspot_id: 39}),
  ee.Feature(ee.Geometry.Point([77.055261, 28.446411]), {hotspot_id: 40}),
  ee.Feature(ee.Geometry.Point([77.04267416878426, 28.45457384545627]), {hotspot_id: 42}),
  ee.Feature(ee.Geometry.Point([77.04201403689488, 28.460983716779324]), {hotspot_id: 43}),
  ee.Feature(ee.Geometry.Point([77.04544938112207, 28.453822325874043]), {hotspot_id: 44}),
  ee.Feature(ee.Geometry.Point([77.04857849109919, 28.46407179037433]), {hotspot_id: 45}),
  ee.Feature(ee.Geometry.Point([77.0552324678936, 28.446715679698045]), {hotspot_id: 46}),
  ee.Feature(ee.Geometry.Point([77.03481040360523, 28.451675567723687]), {hotspot_id: 47}),
  ee.Feature(ee.Geometry.Point([77.064065, 28.434887]), {hotspot_id: 49}),
  ee.Feature(ee.Geometry.Point([77.074298, 28.417193]), {hotspot_id: 50}),
  ee.Feature(ee.Geometry.Point([77.064471, 28.4321]), {hotspot_id: 51}),
  ee.Feature(ee.Geometry.Point([77.057529, 28.408213]), {hotspot_id: 55}),
  ee.Feature(ee.Geometry.Point([77.058406, 28.412003]), {hotspot_id: 56}),
  ee.Feature(ee.Geometry.Point([77.05495, 28.400554]), {hotspot_id: 57}),
  ee.Feature(ee.Geometry.Point([77.07395, 28.376033]), {hotspot_id: 58}),
  ee.Feature(ee.Geometry.Point([77.074752, 28.377364]), {hotspot_id: 59}),
  ee.Feature(ee.Geometry.Point([77.066523, 28.393465]), {hotspot_id: 60}),
  ee.Feature(ee.Geometry.Point([77.079962, 28.406628]), {hotspot_id: 61}),
  ee.Feature(ee.Geometry.Point([77.043733, 28.410535]), {hotspot_id: 62}),
  ee.Feature(ee.Geometry.Point([77.039786, 28.411234]), {hotspot_id: 63}),
  ee.Feature(ee.Geometry.Point([77.035591, 28.411269]), {hotspot_id: 64}),
  ee.Feature(ee.Geometry.Point([77.031686, 28.409884]), {hotspot_id: 65}),
  ee.Feature(ee.Geometry.Point([77.009124, 28.4145231]), {hotspot_id: 66}),
  ee.Feature(ee.Geometry.Point([77.005692, 28.428727]), {hotspot_id: 67}),
  ee.Feature(ee.Geometry.Point([77.01369, 28.422028]), {hotspot_id: 68}),
  ee.Feature(ee.Geometry.Point([77.0453745, 28.4005059]), {hotspot_id: 69}),
  ee.Feature(ee.Geometry.Point([77.043861, 28.390209]), {hotspot_id: 70}),
  ee.Feature(ee.Geometry.Point([77.054534, 28.398156]), {hotspot_id: 71}),
  ee.Feature(ee.Geometry.Point([77.052945, 28.388121]), {hotspot_id: 72}),
  ee.Feature(ee.Geometry.Point([77.078915, 28.361118]), {hotspot_id: 73}),
  ee.Feature(ee.Geometry.Point([77.062405, 28.354326]), {hotspot_id: 74}),
  ee.Feature(ee.Geometry.Point([77.065527, 28.348545]), {hotspot_id: 75}),
  ee.Feature(ee.Geometry.Point([77.1096, 28.42204]), {hotspot_id: 77}),
  ee.Feature(ee.Geometry.Point([77.14457666, 28.429778333]), {hotspot_id: 78}),
  ee.Feature(ee.Geometry.Point([77.094937, 28.420036]), {hotspot_id: 80}),
  ee.Feature(ee.Geometry.Point([77.096659, 28.393222]), {hotspot_id: 81}),
  ee.Feature(ee.Geometry.Point([77.097278, 28.393006]), {hotspot_id: 82}),
  ee.Feature(ee.Geometry.Point([77.096738, 28.39301]), {hotspot_id: 83}),
  ee.Feature(ee.Geometry.Point([77.095611, 28.405003]), {hotspot_id: 84}),
  ee.Feature(ee.Geometry.Point([77.0888355, 28.4394786]), {hotspot_id: 87}),
  ee.Feature(ee.Geometry.Point([77.0810635, 28.4300435]), {hotspot_id: 88}),
  ee.Feature(ee.Geometry.Point([77.10503222, 28.43490863405773]), {hotspot_id: 89}),
  ee.Feature(ee.Geometry.Point([77.0741072, 28.4206034]), {hotspot_id: 90}),
  ee.Feature(ee.Geometry.Point([77.085117, 28.4163823]), {hotspot_id: 91}),
  ee.Feature(ee.Geometry.Point([77.079777, 28.468223]), {hotspot_id: 92}),
  ee.Feature(ee.Geometry.Point([77.077308, 28.47669]), {hotspot_id: 93}),
  ee.Feature(ee.Geometry.Point([77.079653, 28.469133]), {hotspot_id: 94}),
  ee.Feature(ee.Geometry.Point([77.0904361, 28.4740801]), {hotspot_id: 97}),
  ee.Feature(ee.Geometry.Point([77.081424, 28.45418]), {hotspot_id: 98}),
  ee.Feature(ee.Geometry.Point([77.07237, 28.447259]), {hotspot_id: 99}),
  ee.Feature(ee.Geometry.Point([77.064886, 28.447367]), {hotspot_id: 100}),
  ee.Feature(ee.Geometry.Point([77.060052, 28.458293]), {hotspot_id: 101}),
  ee.Feature(ee.Geometry.Point([77.0611712, 28.4590552]), {hotspot_id: 102}),
  ee.Feature(ee.Geometry.Point([77.06314722, 28.457384198]), {hotspot_id: 103}),
  ee.Feature(ee.Geometry.Point([77.05405, 28.4762397]), {hotspot_id: 104}),
  ee.Feature(ee.Geometry.Point([77.0618971, 28.4848073]), {hotspot_id: 105}),
  ee.Feature(ee.Geometry.Point([77.0507599, 28.4715522]), {hotspot_id: 106}),
  ee.Feature(ee.Geometry.Point([77.0402416, 28.4711101]), {hotspot_id: 107}),
  ee.Feature(ee.Geometry.Point([77.035213, 28.478481]), {hotspot_id: 108}),
  ee.Feature(ee.Geometry.Point([77.034906, 28.476209]), {hotspot_id: 109}),
  ee.Feature(ee.Geometry.Point([77.0362136, 28.4574472]), {hotspot_id: 110}),
  ee.Feature(ee.Geometry.Point([77.0369076, 28.4567118]), {hotspot_id: 111}),
  ee.Feature(ee.Geometry.Point([77.0322882, 28.4623387]), {hotspot_id: 112}),
  ee.Feature(ee.Geometry.Point([77.0314581, 28.4585113]), {hotspot_id: 113}),
  ee.Feature(ee.Geometry.Point([77.0296787, 28.4480373]), {hotspot_id: 114}),
  ee.Feature(ee.Geometry.Point([77.0325189, 28.4528888]), {hotspot_id: 115}),
  ee.Feature(ee.Geometry.Point([77.016491, 28.449237]), {hotspot_id: 116}),
  ee.Feature(ee.Geometry.Point([77.010123, 28.457897]), {hotspot_id: 117}),
  ee.Feature(ee.Geometry.Point([77.01203, 28.460398]), {hotspot_id: 118}),
  ee.Feature(ee.Geometry.Point([77.018694, 28.462491]), {hotspot_id: 119}),
  ee.Feature(ee.Geometry.Point([77.0278116, 28.4682442]), {hotspot_id: 123}),
  ee.Feature(ee.Geometry.Point([77.011929, 28.465266]), {hotspot_id: 124}),
  ee.Feature(ee.Geometry.Point([77.006215, 28.48708]), {hotspot_id: 125}),
  ee.Feature(ee.Geometry.Point([77.006475, 28.481755]), {hotspot_id: 126}),
  ee.Feature(ee.Geometry.Point([77.001113, 28.485158]), {hotspot_id: 127}),
  ee.Feature(ee.Geometry.Point([77.012811, 28.484325]), {hotspot_id: 128}),
  ee.Feature(ee.Geometry.Point([77.009221, 28.47511]), {hotspot_id: 129}),
  ee.Feature(ee.Geometry.Point([77.009221, 28.47511]), {hotspot_id: 130}),
  ee.Feature(ee.Geometry.Point([77.006334, 28.495367]), {hotspot_id: 131}),
  ee.Feature(ee.Geometry.Point([77.006604, 28.493615]), {hotspot_id: 132}),
  ee.Feature(ee.Geometry.Point([77.005764, 28.492844]), {hotspot_id: 133}),
  ee.Feature(ee.Geometry.Point([77.00564, 28.49233]), {hotspot_id: 134}),
  ee.Feature(ee.Geometry.Point([77.004828, 28.490451]), {hotspot_id: 135}),
  ee.Feature(ee.Geometry.Point([77.00206, 28.490176]), {hotspot_id: 136}),
  ee.Feature(ee.Geometry.Point([77.005922, 28.483926]), {hotspot_id: 137}),
  ee.Feature(ee.Geometry.Point([77.005733, 28.483984]), {hotspot_id: 138}),
  ee.Feature(ee.Geometry.Point([77.007244, 28.486648]), {hotspot_id: 139}),
  ee.Feature(ee.Geometry.Point([77.006831, 28.48673]), {hotspot_id: 140}),
  ee.Feature(ee.Geometry.Point([77.006215, 28.48708]), {hotspot_id: 141}),
  ee.Feature(ee.Geometry.Point([77.016686, 28.477787]), {hotspot_id: 144}),
  ee.Feature(ee.Geometry.Point([77.015282, 28.490243]), {hotspot_id: 145}),
  ee.Feature(ee.Geometry.Point([77.011921, 28.486968]), {hotspot_id: 146}),
  ee.Feature(ee.Geometry.Point([77.011567, 28.48786]), {hotspot_id: 147}),
  ee.Feature(ee.Geometry.Point([77.013175, 28.490448]), {hotspot_id: 148}),
  ee.Feature(ee.Geometry.Point([77.02287, 28.490075]), {hotspot_id: 153}),
  ee.Feature(ee.Geometry.Point([77.02628, 28.452418]), {hotspot_id: 154}),
  ee.Feature(ee.Geometry.Point([77.00941, 28.468794]), {hotspot_id: 155}),
  ee.Feature(ee.Geometry.Point([77.014062, 28.468684]), {hotspot_id: 156})
]);

var RADIUS = 250;  // metres

// --- NASA SRTM GL1 v3, 1 arc-second (~30 m), acquired Feb 2000 ---
var dem = ee.Image('USGS/SRTMGL1_003').select('elevation');
var slope = ee.Terrain.slope(dem).rename('slope_deg');

// --- ESA WorldCover v200, 10 m, 2021 ---
var wc = ee.ImageCollection('ESA/WorldCover/v200').first().select('Map');
var valid = wc.neq(0);
var built = wc.eq(50).multiply(100).rename('builtup_pct_250m').updateMask(valid);
var veg = wc.remap([10,20,30,40,90,95,100],[1,1,1,1,1,1,1],0).multiply(100)
            .rename('vegetation_pct_250m').updateMask(valid);

// point values (nearest native pixel)
var pointVals = dem.rename('elevation_m').addBands(slope)
  .sampleRegions({collection: pts, properties: ['hotspot_id'], scale: 30, geometries: false});

// 250 m buffer statistics
var buffers = pts.map(function(f) { return f.buffer(RADIUS); });
var meanElev = dem.rename('mean_elev_250m').reduceRegions({
  collection: buffers, reducer: ee.Reducer.mean(), scale: 30});
var lc = built.addBands(veg).reduceRegions({
  collection: buffers, reducer: ee.Reducer.mean(), scale: 10});

// join everything on hotspot_id
var out = pointVals.map(function(f) {
  var me = ee.Feature(meanElev.filter(ee.Filter.eq('hotspot_id', f.get('hotspot_id'))).first());
  var l  = ee.Feature(lc.filter(ee.Filter.eq('hotspot_id', f.get('hotspot_id'))).first());
  var elev = ee.Number(f.get('elevation_m'));
  var m = ee.Number(me.get('mean'));
  return f.set({
    mean_elev_250m: m,
    relative_elev_m: elev.subtract(m),
    builtup_pct_250m: l.get('builtup_pct_250m'),
    vegetation_pct_250m: l.get('vegetation_pct_250m')
  });
});

print('Rows:', out.size(), out.limit(5));
Map.centerObject(pts, 11); Map.addLayer(pts, {color: 'red'}, 'hotspots');

Export.table.toDrive({
  collection: out,
  description: 'gee_features',
  fileFormat: 'CSV',
  selectors: ['hotspot_id','elevation_m','slope_deg','mean_elev_250m','relative_elev_m',
              'builtup_pct_250m','vegetation_pct_250m']
});
