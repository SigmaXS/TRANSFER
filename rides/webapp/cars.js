// Model names stay independent of UI language. Existing profiles use the same car string.
const fleetRows = `
Lincoln:MKZ
Audi:A1,A2,A3,A4,A4 allroad,A5,A6,A6 allroad,A7,A8,Q2,Q3,Q4 e-tron,Q5,Q6 e-tron,Q7,Q8,e-tron,Q8 e-tron,e-tron GT,TT,R8,S3,S4,S5,S6,S7,S8,SQ5,SQ7,SQ8,RS3,RS4,RS5,RS6,RS7,RS Q8,RS Q3,S1,S2,SQ2,SQ6 e-tron,RS2,TT RS,TTS,A6 e-tron,Q5 Sportback,Q3 Sportback,A1 citycarver,Cabriolet,Coupe,Quattro,50,80,90,100,200,V8
Mercedes-Benz:A-Class,B-Class,C-Class,CLA,CLC,CLK,CLS,E-Class,S-Class,CL,SL,SLK,GLA,GLB,GLC,GLK,GLE,GL,GLS,ML,G-Class,R-Class,V-Class,Viano,Vito,Sprinter,Citan,Marco Polo,T-Class,EQV,EQA,EQB,EQC,EQE,EQS,190,124
BMW:1 Series,2 Series,3 Series,4 Series,5 Series,6 Series,7 Series,8 Series,X1,X2,X3,X4,X5,X6,X7,XM,M2,M3,M4,M5,M6,M8,i3,i4,i5,i7,i8,iX,iX1,iX3,Z4
Volkswagen:Golf,Golf Plus,Passat,Passat CC,CC,Polo,Jetta,Arteon,Bora,Caddy,Multivan,Caravelle,Transporter,Crafter,LT,Sharan,Touran,Tiguan,Touareg,T-Roc,T-Cross,Taigo,Amarok,ID.3,ID.4,ID.5,ID.6,ID.7,ID. Buzz,Beetle,Up,Taos
Toyota:Avalon,Prius,Prius+,Prius Alpha,Camry,Corolla,Auris,Avensis,Yaris,Yaris Cross,Corolla Cross,C-HR,RAV4,Highlander,Land Cruiser,Land Cruiser Prado,Hilux,Sienna,Alphard,Verso,Proace,Proace Verso,Mirai,bZ4X,Venza,Aygo,Previa
Škoda:Octavia,Superb,Fabia,Rapid,Scala,Kodiaq,Karoq,Kamiq,Yeti,Roomster,Enyaq,Elroq,Praktik
Renault:Logan,Sandero,Duster,Lodgy,Clio,Megane,Scenic,Grand Scenic,Laguna,Talisman,Fluence,Symbol,Kangoo,Trafic,Master,Modus,Espace,Kadjar,Koleos,Captur,Arkana,Austral,Zoe
Dacia:Logan,Logan MCV,Sandero,Sandero Stepway,Duster,Lodgy,Dokker,Jogger,Spring,Bigster
Opel:Astra,Corsa,Vectra,Insignia,Zafira,Zafira Life,Meriva,Vivaro,Movano,Combo,Mokka,Grandland,Crossland,Omega,Antara
Ford:Focus,Fiesta,Fusion,Mondeo,Galaxy,S-Max,C-Max,Kuga,Escape,Explorer,Edge,Puma,Transit,Transit Custom,Tourneo Custom,Tourneo Connect,Mustang Mach-E,Ranger
Hyundai:Accent,Elantra,Sonata,Solaris,Getz,i10,i20,i30,i40,Tucson,Santa Fe,Kona,Ioniq,Ioniq 5,Ioniq 6,Staria,H-1,Starex,Creta,Palisade
Kia:Ceed,Rio,Optima,K5,K7,Sportage,Sorento,Niro,Soul,Carens,Carnival,EV6,EV9,Stonic,Picanto,Seltos,Cerato
Nissan:Leaf,Qashqai,X-Trail,Juke,Note,Micra,Almera,Primera,Teana,Sentra,Rogue,Murano,Pathfinder,Patrol,NV200,Primastar,Ariya
Honda:Civic,Accord,CR-V,HR-V,Insight,Jazz,Fit,Odyssey,Pilot,Clarity
Mazda:2,3,5,6,CX-3,CX-30,CX-5,CX-7,CX-9,CX-60,CX-90
Lexus:CT,IS,ES,GS,LS,UX,NX,RX,GX,LX,TX
Peugeot:206,207,208,301,307,308,407,408,508,2008,3008,5008,Partner,Rifter,Expert,Traveller,Boxer
Citroën:C1,C2,C3,C4,C4 Picasso,Grand C4 Picasso,C5,C5 Aircross,Berlingo,Jumpy,SpaceTourer,Jumper
Fiat:500,500L,Tipo,Punto,Panda,Doblo,Scudo,Ducato,Freemont,Talento
Mitsubishi:Lancer,Outlander,ASX,Pajero,Eclipse Cross,Colt,L200
Chevrolet:Aveo,Cruze,Lacetti,Malibu,Volt,Bolt,Captiva,Orlando,Spark,Equinox,Trax
BYD:Song Plus DM-i,Song Plus EV,Song Pro,Seal,Seal 6 DM-i,Seal 6 DM-i Touring,Seal U,Seal 06,Atto 3,Yuan Plus,Dolphin,Qin Plus,Han,Tang,Seagull,Song L
Tesla:Model 3,Model Y,Model S,Model X
Volvo:S40,S60,S80,S90,V40,V50,V60,V70,V90,XC40,XC60,XC70,XC90,EX30
Porsche:Cayenne,Macan,Panamera,Taycan,911
Land Rover:Range Rover,Range Rover Sport,Range Rover Evoque,Range Rover Velar,Discovery,Discovery Sport,Freelander,Defender
SEAT:Leon,Ibiza,Toledo,Alhambra,Altea,Ateca,Arona,Tarraco
Suzuki:Swift,Vitara,Grand Vitara,SX4,S-Cross,Ignis
Subaru:Forester,Impreza,Legacy,Outback,XV,Crosstrek
Jeep:Compass,Cherokee,Grand Cherokee,Renegade,Wrangler
Chrysler:Pacifica,Voyager,Grand Voyager,300
Dodge:Journey,Grand Caravan,Durango,Charger
Infiniti:FX,Q50,QX50,QX60,QX70,QX80
MINI:Cooper,Countryman,Clubman
Jaguar:XE,XF,F-Pace,I-Pace
Alfa Romeo:Giulia,Giulietta,Stelvio,159
Cupra:Formentor,Leon,Born
Smart:Fortwo,Forfour
Lada:Vesta,Granta,Kalina,Priora,Largus,Niva,2107,2109,2110
Daewoo:Lanos,Matiz,Nexia
ЗАЗ:Lanos,Sens,Vida,Forza
ГАЗ:Газель,Соболь,Волга
Iveco:Daily
MAN:TGE,Lion's Coach
Setra:S 415,S 416,S 517
Geely:Coolray,Atlas,Monjaro,Emgrand,Tugella,Geometry C
Chery:Tiggo 4,Tiggo 7 Pro,Tiggo 8 Pro,Arrizo 6
Haval:Jolion,H6,F7
MG:4,5,ZS,HS
Zeekr:001,007,X,7X
Li Auto:L6,L7,L8,L9
`;
const fleet = new Map(fleetRows.trim().split('\n').map(line => {
  const [make, models] = line.split(':');
  return [make, models.split(',')];
}));
const generations = {
  'Kia K5':'JF DL3','Kia K7':'VG YG',
  'Toyota Avalon':'XX40 XX50',
  'Lincoln MKZ':'II II-FL','Škoda Kodiaq':'I II',
  'Kia Carnival':'YP KA4',
  'Ford Fusion':'II','Toyota Prius+':'XW40','Toyota Prius Alpha':'XW40',
  'Audi A3':'8L 8P 8V 8Y', 'Audi A4':'B5 B6 B7 B8 B9', 'Audi A5':'8T F5 B10',
  'Audi A6':'C4 C5 C6 C7 C8 C9','Audi A7':'4G 4K','Audi A8':'D2 D3 D4 D5',
  'Audi Q3':'8U F3','Audi Q5':'8R FY GU','Audi Q7':'4L 4M','Audi Q8':'4M',
  'Mercedes-Benz C-Class':'W202 W203 W204 W205 W206','Mercedes-Benz E-Class':'W124 W210 W211 W212 W213 W214',
  'Mercedes-Benz S-Class':'W140 W220 W221 W222 W223','Mercedes-Benz Vito':'W638 W639 W447',
  'Mercedes-Benz Sprinter':'W901 W906 W907 W910','Mercedes-Benz V-Class':'W638 W447',
  'Mercedes-Benz GLC':'X253 X254','Mercedes-Benz GLE':'W166 V167',
  'BMW 3 Series':'E36 E46 E90 F30 G20','BMW 5 Series':'E34 E39 E60 F10 G30 G60',
  'BMW 7 Series':'E38 E65 F01 G11 G70','BMW X3':'E83 F25 G01 G45','BMW X5':'E53 E70 F15 G05','BMW X6':'E71 F16 G06',
  'Toyota Prius':'XW10 XW20 XW30 XW50 XW60','Toyota Camry':'XV30 XV40 XV50 XV70 XV80',
  'Volkswagen Golf':'III IV V VI VII VIII','Volkswagen Passat':'B3 B4 B5 B6 B7 B8 B9',
  'Volkswagen Transporter':'T4 T5 T6 T6.1 T7','Škoda Octavia':'A4 A5 A7 A8'
};

// Sprite order is fixed. Never use another generation's image for a selected generation.
const fleetArt = new Map([
  ['Audi A4','B9'],['Audi A6','C7'],['Audi Q5','FY'],['Audi Q7','4M'],
  ['Mercedes-Benz E-Class','W213'],['Mercedes-Benz Vito','W447'],['Mercedes-Benz Sprinter','W907'],['Mercedes-Benz C-Class','W205'],
  ['BMW 5 Series','F10'],['BMW X5','F15'],['Toyota Prius','XW30'],['Toyota Camry','XV50'],
  ['Volkswagen Passat','B8'],['Volkswagen Transporter','T6'],['Škoda Octavia','A7'],['BYD Song Plus DM-i','']
].map(([key,gen],index)=>[key,{gen,index}]));
// Keep shadows and highlights close to neutral when tinting a silver car.
const carPaint = {
  'Серебристый':'#bfc8d3','Чёрный':'#242730','Белый':'#f2f4f8','Серый':'#707783',
  'Синий':'#2861bc','Красный':'#cb303b','Зелёный':'#20865b','Бежевый':'#cfb38f'
};
function paintFilter(name) {
  if (!Object.hasOwn(carPaint,name) || name==='Серебристый') return 'none';
  const id='paint-'+Object.keys(carPaint).indexOf(name);
  if(!document.getElementById(id)){
    const channels = ['R','G','B'].map((channel,i)=>{
      const level=parseInt(carPaint[name].slice(i*2+1,i*2+3),16)/255;
      const curve = [0,.12,.23,.23+level*.19,.18+level*.47,.13+level*.72,.18+level*.79,.52+level*.48,1];
      return '<feFunc'+channel+' type="table" tableValues="'+curve.join(' ')+'"/>';
    }).join('');
    document.body.insertAdjacentHTML('beforeend','<svg aria-hidden="true" width="0" height="0" style="position:absolute"><defs><filter color-interpolation-filters="sRGB" id="'+id+'"><feComponentTransfer>'+channels+'</feComponentTransfer></filter></defs></svg>');
  }
  return 'url(#'+id+')';
}
const carBodies = {'Седан':'sedan','Кроссовер':'suv','Внедорожник':'suv','Хэтчбек':'hatch','Лифтбек':'sedan','Универсал':'wagon','Минивэн':'van','Микроавтобус':'van','Купе':'sedan','Пикап':'suv'};
const fleetKey = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[- ]/g,'');
const fleetNames = new Map([...fleet].flatMap(([make,models])=>models.map(model=>[make+' '+model,{make,model}])));
const carAliases = {
  'Kia K5':['Киа К5','Киа K5','К5'],
  'Kia K7':['Киа К7','Киа K7','К7','Cadenza','K7 Premier'],
  'BYD Seal':['БИД Сил','BYD Seal седан'],
  'BYD Seal 6 DM-i Touring':['BYD Seal универсал','BYD Seal Touring','BYD Seal 6 Touring','Seal 06 Touring'],
  'Toyota Avalon':['Тойота Авалон','Тойота Авалон гибрид','Avalon Hybrid'],
  'Lincoln MKZ':['Линкольн МКЗ','Линкольн МКЗ 2013','Линкольн MKZ','Lincoln MKZ 2017'],
  'Škoda Kodiaq':['Шкода Кодиак','Кодиак','Школа Кодиак','Шкода Кодьяк','Skoda Kodiak'],
  'Mazda CX-7':['Мазда CX7','Мазда СХ7'],
  'Kia Carnival':['Karnival','Киа Карнивал','Кия Карнивал','Sedona','Карнивал'],
  'Renault Talisman':['Reno Talisman','Рено Талисман','Рено Талисман универсал','Talisman Grandtour','Talisman Estate'],
  'Volkswagen Touran':['Туран','Тоуран','VW Touran'],
  'Mercedes-Benz Vito':['Вито','Мерседес Вито','W639','W447'],
  'Audi A4':['Ауди А4','Ауди A4','A4 B8'],
  'BMW X3':['БМВ Х3','БМВ X3','X3 F25','X3 G01'],
  'Lexus RX':['RX 270','RX 300','RX 350','RX 350h','RX 450h','RX 500h','РХ'],
  'Lexus NX':['NX 200t','NX 250','NX 300h','NX 350h','NX 450h+','НХ'],
  'Lexus ES':['ЕС','ЕС 300h','ES 200','ES 250','ES 300h','ES 350'],
  'Lexus UX':['UX 200','UX 250h','UX 300h'],
  'Lexus LX':['LX 500d','LX 600','LX 700h'],
  'Lexus GX':['GX 460'],
  'Lexus LS':['LS 500h'],
  'Toyota Prius+':['Prius V','Prius V+','Prius Plus','Приус плюс','Приус в','Приус+'],
  'Ford Fusion':['Форд Фьюжн','Форд Фьюжен','Форд Фюжн'],
  'Toyota Camry':['Тойота Камри','Кэмри','Toyta Camry'],
  'Audi A6':['Ауди А6','Ауди A6'],
  'Mercedes-Benz E-Class':['Мерседес Е класс','Мерседес E класс','Mercedes E','Mersdesed E Class','W212','W213']
};
function readVehicle(raw) {
  const [key, ...parts] = String(raw || '').split(' · ');
  const known = fleetNames.get(key);
  if (!known) return null;
  const gens = (generations[key] || '').split(' ');
  const gen = parts.find(x=>gens.includes(x)) || '';
  const year = parts.find(x=>/^\d{4}$/.test(x)) || '';
  const body = parts.find(x=>Object.hasOwn(carBodies,x)) || '';
  const paint = parts.find(x=>Object.hasOwn(carPaint,x)) || '';
  if ([key,gen,year,body,paint].filter(Boolean).join(' · ') !== raw) return null;
  return {...known,key,gen,year,body,paint};
}
// Approximate model-year boundaries. A selected generation overrides the year.
// Negative indices refer to an existing thumbnail in the original sheet.
const popularCars = new Map([
  ['Ford Fusion', [['II',2013,2016,0],['II',2017,2020,1]]],
  ['Toyota Prius+', [['XW40',2011,2014,2],['XW40',2015,2021,3]]],
  ['Toyota Camry', [['XV50',2012,2014,-1],['XV50',2015,2017,4],['XV70',2018,2024,5]]],
  ['Audi A6', [['C7',2011,2014,-1],['C7',2015,2017,6],['C8',2018,2025,7]]],
  ['Mercedes-Benz E-Class', [['W212',2009,2012,8],['W212',2013,2015,9],['W213',2016,2020,10],['W213',2021,2023,11]]],
  ['Toyota Prius', [['XW30',2009,2015,-1],['XW50',2016,2022,12]]],
  ['BMW 5 Series', [['F10',2010,2016,-1],['G30',2017,2023,13]]],
  ['Volkswagen Passat', [['B7',2010,2014,14],['B8',2015,2023,-1]]],
  ['Škoda Octavia', [['A7',2013,2019,-1],['A8',2020,2026,15]]]
]);
popularCars.set('Toyota Prius Alpha',popularCars.get('Toyota Prius+'));
// Second sheet, in row order. Keep the generation selector and image lookup together.
const extraCars=[
  ['Toyota RAV4','XA50',2019,2025,'suv'],
  ['Kia Sportage','QL',2016,2021,'suv'],
  ['Dacia Duster','II',2018,2023,'suv'],
  ['Volkswagen Tiguan','II',2016,2023,'suv'],
  ['Volkswagen Golf','VII',2013,2019,'hatch'],
  ['Renault Megane','IV',2016,2023,'wagon'],
  ['Škoda Superb','III',2015,2023,'Лифтбек'],
  ['Dacia Logan','II',2013,2020,'Седан'],
  ['Toyota Corolla','E210',2019,2026,'Седан'],
  ['Hyundai Tucson','TL',2015,2020,'suv'],
  ['Nissan Qashqai','J11',2014,2021,'suv'],
  ['Ford Focus','III',2015,2018,'hatch'],
  ['Mercedes-Benz V-Class','W447',2014,2023,'van'],
  ['Renault Trafic','III',2014,2025,'van'],
  ['Ford Transit Custom','I',2013,2023,'van'],
  ['Volkswagen Crafter','II',2017,2026,'van'],
  // Premium sheet, starting at index 32.
  ['Volkswagen Touran','5T',2015,2026,'van'],
  ['Mercedes-Benz Vito','W639',2003,2014,'van'],
  ['BMW X3','F25',2010,2016,'suv'],
  ['BMW X3','G01',2017,2024,'suv'],
  ['Audi A4','B8',2008,2015,'Седан'],
  ['Lexus RX','AL10',2009,2015,'suv'],
  ['Lexus RX','AL20',2016,2022,'suv'],
  ['Lexus RX','AL30',2023,2026,'suv'],
  ['Lexus NX','AZ10',2014,2021,'suv'],
  ['Lexus NX','AZ20',2022,2026,'suv'],
  ['Lexus ES','XV60',2012,2018,'Седан'],
  ['Lexus ES','XZ10',2019,2025,'Седан'],
  ['Lexus UX','ZA10',2019,2026,'suv'],
  ['Lexus LX','J310',2022,2026,'suv'],
  ['Lexus GX','J150',2010,2023,'suv'],
  ['Lexus LS','XF50',2018,2026,'Седан']
];
extraCars.forEach(([key,gen,start,end],i)=>{
  const codes=new Set((generations[key]||'').split(' ').filter(Boolean));
  codes.add(gen);
  generations[key]=[...codes].join(' ');
  if(!popularCars.has(key))popularCars.set(key,[]);
  popularCars.get(key).push([gen,start,end,i+16]);
});
// Coordinates in a 160 x 128 reference tile, in sheet order.
// Front/rear hub centers, windshield left/right/baseline, roof, light line, sill.
const fleetMasks=[
 [105,86,150,79,43,107,52,29,63,94],[102,86,148,78,43,106,52,29,63,94],[99,85,144,77,38,102,46,21,56,93],[97,84,145,76,38,102,44,19,55,92],
 [107,85,150,72,41,112,44,20,60,94],[90,88,144,80,28,86,46,18,60,96],[90,94,144,84,24,89,47,0,60,99],[101,86,147,77,42,105,50,26,63,94],
 [106,87,151,77,44,110,50,26,62,94],[104,85,149,76,39,108,45,18,57,92],[100,88,147,78,32,90,50,24,61,96],[103,87,147,78,37,103,51,26,62,95],
 [103,91,149,81,39,102,55,31,68,99],[93,95,147,82,24,87,48,17,62,99],[98,92,145,81,35,102,55,29,68,99],[102,92,149,82,35,101,49,22,61,99],
 [109,89,150,73,42,111,48,23,62,97],[107,88,148,72,41,109,48,23,62,96],[98,89,146,74,31,88,47,16,60,97],[98,89,146,74,31,88,47,16,60,97],
 [108,86,150,72,41,107,46,22,60,94],[108,86,149,72,42,109,46,22,60,94],[108,85,151,72,41,112,44,19,59,93],[108,86,150,74,41,112,45,20,60,94],
 [105,84,149,72,43,111,46,20,59,93],[107,85,149,72,43,111,46,20,59,93],[107,85,150,72,42,111,45,20,59,93],[107,85,149,72,43,112,45,20,59,93],
 [105,86,150,73,38,102,49,22,62,94],[102,87,148,73,42,111,47,22,62,95],[104,87,149,73,38,105,48,22,62,95],[106,87,149,72,39,108,48,21,62,95],
 [109,91,153,79,38,109,44,16,54,97],[107,90,151,79,35,107,44,17,52,96],[104,92,150,80,32,104,45,15,54,98],[106,90,150,78,39,109,45,17,57,96],
 [105,89,150,78,30,103,49,19,64,96],[101,88,147,76,31,102,48,20,62,95],[105,89,147,76,33,106,48,21,62,96],[99,91,147,78,29,100,47,19,60,97],
 [101,88,149,76,33,99,49,23,60,95],[102,89,149,76,32,105,45,17,56,96],[99,89,149,77,32,103,45,18,56,96],[105,91,151,78,33,104,50,22,63,97],
 [93,96,149,82,24,88,50,18,65,103],[91,97,147,84,20,87,50,19,65,103],[95,101,146,88,20,82,54,22,69,107],[89,100,145,87,20,83,53,7,69,106],
 [100,93,151,81,32,97,50,18,65,100],[94,92,146,81,24,88,46,16,62,98],[98,90,148,78,37,102,45,17,57,96],[98,90,148,78,37,102,45,17,57,96],
 [106,91,151,79,39,110,51,24,64,98],[103,88,148,77,30,101,43,14,55,95],[105,90,148,78,32,103,44,15,56,96],[103,90,149,78,33,103,44,15,55,96],
 [109,89,151,78,34,108,44,16,56,96],[109,89,151,78,34,108,42,14,55,96],[104,89,147,77,30,99,48,22,62,96],[106,89,150,77,35,110,49,23,63,96],
 [107,92,150,79,38,105,49,21,61,98],[109,87,149,77,30,99,39,10,51,94],[105,90,147,78,28,99,44,12,54,96],[104,94,150,81,34,104,52,25,65,100],
 [89,88,147,80,39,94,55,31,67,96],[85,88,146,80,37,91,55,30,67,96],[88,92,146,84,30,88,55,29,65,100],[89,92,145,84,33,93,55,30,65,100],
 [106,96,150,83,40,106,51,20,67,104],[106,96,150,83,40,106,51,20,67,104],[110,95,154,82,40,111,50,19,62,101],[110,95,154,82,35,102,52,19,65,101],
 [110,88,151,75,39,109,48,18,61,100],[107,88,150,75,39,109,48,18,61,100],
 [109,88,153,77,39,108,48,25,61,101],[108,88,152,77,39,108,48,25,61,101],
 [105,87,150,76,41,108,48,23,60,98],[105,87,150,76,41,108,48,23,60,98],
 [105,87,150,76,41,108,48,23,60,98],[105,87,150,76,41,108,48,23,60,98],
 [106,86,152,75,42,109,45,21,58,96],[106,86,150,75,42,109,45,21,58,96],[108,86,151,75,42,109,45,21,58,96],
 [107,83,154,71,42,108,43,19,55,94],[106,83,150,71,42,108,43,19,55,94],[110,83,152,71,42,108,43,19,55,94],
 [108,85,154,72,43,110,44,19,57,95],[105,85,150,72,42,108,44,19,57,95],[98,85,149,72,35,101,44,19,57,95]
];
function panelStyle(v,id){
  const [x,y,r,t,a,b,h,roof,l,s]=fleetMasks[id];
  const pct=(x,y)=>x/1.6+'% '+y/1.28+'%';
  const arch=id>=68?24:21;
  const van=[5,6,13,44,45,46,47,48,49,66,67].includes(id);
  const nose=x-16, mid=nose*.48, bottom=s-1;
  const top=roof+([6,47].includes(id)?16:4);
  const side=[[0,l],[0,h],[a+2,h],[b,h+1],[b+9,top],[a,top],[a,roof-3],
    [160,roof-3],[160,top],[b+14,top],[b+4,h+4],[r-4,h-2],[160,h-5],
    [160,t-16],[r,t-18],[r-6,t-15],[r-10,t-6],[r-11,t+7],[x+13,s],[x+12,y-8],[x+8,y-arch+4],[x,y-arch],[x-7,y-arch+4],[x-12,y-8],[x-14,s],[0,bottom]];
  const rings=[side,
    // Keep the lamps, grille and number plate neutral.
    [[3,l-1],[mid,l+4],[nose+3,l-3],[nose-3,l+9],[mid+20,l+10],[mid+14,l+15],[mid-16,l+15],[mid-21,l+10],[4,l+8]],
    [[mid-14,l+15],[mid+14,l+15],[mid+14,bottom-6],[mid-14,bottom-6]]
  ];
  if(id>=72 && id<80){
    rings[1]=[[6,l-5],[40,l+2],[103,l-6],[92,l+9],[64,l+12],[23,l+12],[7,l+9]];
    const width=[33,36,42,44,23,29,31,31][id-72];
    rings[2]=[[42-width+7,l+12],[42+width-7,l+12],[42+width,bottom-3],[42-width,bottom-3]];
  }
  if(van)rings[1][1][1]=l+1;
  const mask=rings.flatMap(points=>[...points,points[0],side[0]]).map(([u,w])=>pct(u,w)).join(',');
  const rim=(u,w,rx,ry)=>'radial-gradient(ellipse '+pct(rx,ry)+' at '+pct(u,w)+',black 86%,transparent 100%)';
  const wheels=rim(x,y,10,arch-2)+','+rim(r,t,6.6,16);
  return '--body-filter:'+paintFilter(v.paint)+';--panel:polygon(evenodd,'+mask+');--wheels:'+wheels;
}
function popularImage(v,rows,big){
  const options=rows.filter(([gen])=>!v.gen || gen===v.gen);
  const year=Number(v.year);
  let row=options.find(([,start,end])=>year>=start && year<=end);
  if(!row && v.gen && options.length){
    row=year>options[options.length-1][2]?options[options.length-1]:options[0];
  }
  if(!row && !year && !v.gen){
    if(fleetArt.has(v.key))return null;
    row=options[options.length-1];
  }
  if(!row){
    const old=fleetArt.get(v.key);
    if(old && (v.gen===old.gen || (!v.gen && year>rows[rows.length-1][2])))return null;
    return '';
  }
  const index=row[3];
  if(index<0)return null;
  if(index>=16){
    const n=index%16, body=extraCars[index-16][4], premium=index>=32;
    if(v.body && v.body!==body && carBodies[v.body]!==body)return '';
    const x=[0.45,33.8,67,100][n%4], y=(premium?[6,35.5,66,96.7]:[5.1,35.1,65.7,97.2])[Math.floor(n/4)];
    return '<div aria-hidden="true" class="fleet-pic '+(premium?'premium':'extra')+(big?' large':'')+'"><i style="background-position:'+x+'% '+y+'%;'+panelStyle(v,index+16)+'"></i></div>';
  }
  const allowed=index===2||index===3 ? ['Минивэн','Универсал','Хэтчбек','Лифтбек'] :
    index===12 ? ['Лифтбек','Хэтчбек'] : index===15 ? ['Седан','Лифтбек','Хэтчбек'] : ['Седан'];
  if(v.body&&!allowed.includes(v.body))return '';
  const x=index%4*100/3, y=[6.4,37.4,68.9,100][Math.floor(index/4)];
  return '<div aria-hidden="true" class="fleet-pic popular'+(big?' large':'')+'"><i style="background-position:'+x+'% '+y+'%;'+panelStyle(v,index+16)+'"></i></div>';
}
function sedanVariant(v,big){
  const es=v.key==='Lexus ES', year=Number(v.year);
  if(v.body && v.body!=='Седан')return '';
  if(!v.gen && year && (year<2013 || year>2024))return es ? popularImage(v,popularCars.get(v.key),big) : '';
  const newer=v.gen ? v.gen===(es?'XZ10':'XX50') : !year || year>=2019;
  const refresh=newer ? (es?2022:2024) : 2016;
  const cell=(newer?2:0)+Number(!year || year>=refresh);
  const y=es ? (newer?94.5:9) : (newer?91:11);
  const style='background-position:'+cell%2*100+'% '+y+'%;'+panelStyle(v,(es?76:72)+cell);
  return '<div aria-hidden="true" class="fleet-pic '+(es?'es':'aval')+(big?' large':'')+'"><i style="'+style+'"></i></div>';
}
function kiaSealImage(v,big){
  const year=Number(v.year);
  let cell;
  if(v.make==='Kia'){
    if(v.body && v.body!=='Седан')return '';
    if(!v.gen && year && (year<2015 || (v.model==='K7' && year>2021)))return '';
    if(v.model==='K5'){
      const early=v.gen?v.gen==='JF':year && year<2020;
      cell=early?0:year && year<2024?1:2;
    }else{
      const early=v.gen?v.gen==='VG':year===2015;
      cell=early?3:year && year<2019?4:5;
    }
  }else{
    const touring=v.model.endsWith('Touring');
    if(touring && v.body && v.body!=='Универсал')return '';
    if(v.body && !['Седан','Универсал'].includes(v.body))return '';
    cell=touring || v.body==='Универсал'?8:v.model==='Seal'?6:7;
  }
  const pos=(cell%3)*50+'% '+[6,50,95][Math.floor(cell/3)]+'%';
  return '<div aria-hidden="true" class="fleet-pic kia'+(big?' large':'')+'"><i style="background-position:'+pos+';'+panelStyle(v,80+cell)+'"></i></div>';
}
function fleetImage(v,big) {
  if(v && ['Kia K5','Kia K7','BYD Seal','BYD Seal 6 DM-i','BYD Seal 6 DM-i Touring','BYD Seal 06'].includes(v.key))return kiaSealImage(v,big);
  if(v?.key==='Toyota Avalon' || v?.key==='Lexus ES')return sedanVariant(v,big);
  if(v && ['Lincoln MKZ','Škoda Kodiaq','Mazda CX-7'].includes(v.key)){
    const year=Number(v.year);
    let cell;
    if(v.key==='Lincoln MKZ'){
      if((v.body && v.body!=='Седан') || (!v.gen && year && (year<2013 || year>2020)))return '';
      cell=v.gen ? Number(v.gen==='II-FL') : Number(!year || year>=2017);
    }else{
      if(v.body && carBodies[v.body]!=='suv')return '';
      if(v.key==='Škoda Kodiaq'){
        if(v.gen==='II' || (!v.gen && year && (year<2016 || year>2023)))return '';
        cell=2;
      }else{
        if(year && (year<2006 || year>2012))return '';
        cell=3;
      }
    }
    return '<div aria-hidden="true" class="fleet-pic mkz'+(big?' large':'')+'"><i style="background-position:'+cell%2*100+'% '+(cell<2?12:88)+'%;'+panelStyle(v,68+cell)+'"></i></div>';
  }
  if(v?.key==='Kia Carnival'){
    if(v.body && carBodies[v.body]!=='van')return '';
    if(!v.gen && v.year && +v.year<2014)return '';
    const gen=v.gen || (v.year && +v.year<2021?'YP':'KA4');
    return '<div aria-hidden="true" class="fleet-pic carnival '+gen.toLowerCase()+(big?' large':'')+'"><i style="'+panelStyle(v,gen==='YP'?66:67)+'"></i></div>';
  }
  if(v?.key==='Renault Talisman'){
    if(v.year && (+v.year<2016 || +v.year>2019))return '';
    if(v.body && !['Седан','Универсал'].includes(v.body))return '';
    const variant=v.body==='Универсал'?' wagon':' sedan';
    return '<div aria-hidden="true" class="fleet-pic talisman'+variant+(big?' large':'')+'"><i style="'+panelStyle(v,v.body==='Универсал'?65:64)+'"></i></div>';
  }
  const variants=v && popularCars.get(v.key);
  if(variants){
    const html=popularImage(v,variants,big);
    if(html!==null)return html;
  }
  const art = v && fleetArt.get(v.key);
  if (!art || (v.gen && art.gen !== v.gen)) return '';
  const type = carBodies[v.body];
  const expected = ['sedan','sedan','suv','suv','sedan','van','van','sedan','sedan','suv','hatch','sedan','sedan','van','sedan','suv'][art.index];
  if (type && type !== expected && !(art.index===10 && v.body==='Лифтбек')) return '';
  const x = art.index%4, y = Math.floor(art.index/4);
  const fx = panelStyle(v,art.index);
  return '<div aria-hidden="true" class="fleet-pic'+(big?' large':'')+'"><i style="background-position:'+x*100/3+'% '+[5.4,35.2,65.9,96.6][y]+'%;'+fx+'"></i></div>';
}
function extendFleet(rows){
  for(const item of rows||[]){
    const make=[...fleet.keys()].find(m=>fleetKey(m)===fleetKey(item.make))||item.make;
    if(!fleet.has(make))fleet.set(make,[]);
    const model=item.model;
    if(fleet.get(make).some(m=>fleetKey(m)===fleetKey(model)))continue;
    fleet.get(make).push(model);
    fleetNames.set(make+' '+model,{make,model});
  }
}
function vehicleEditor(raw) {
  const v = readVehicle(raw);
  const root = $('#vehicle-editor'), input = $('#trf-car');
  const field = (label,id) => '<label class="field"><span>'+label+'</span><select id="vc-'+id+'"></select></label>';
  root.innerHTML = '<div id="vc-preview"></div><div id="vc-catalog">'+
    '<input type="search" id="vc-find" placeholder="Поиск марки или модели" autocomplete="off"><div id="vc-results"></div><button type="button" class="btn sm" id="vc-ask" hidden>Запросить модель</button>'+
    '<div class="vc-grid">'+field('Марка','make')+field('Модель','model')+field('Поколение','gen')+field('Год','year')+field('Кузов','body')+field('Цвет','paint')+'</div>'+
    '<div id="vc-colors"></div></div><button type="button" id="vc-mode"></button><div id="vc-request" hidden><label class="field"><span>Марка и модель</span><input maxlength="60" id="vc-label" placeholder="Например, Kia K8"></label><button type="button" class="btn y sm" id="vc-send">Отправить запрос</button></div>';
  const el = id=>root.querySelector('#vc-'+id);
  const set = (id,values,value) => {
    const select = el(id);
    select.replaceChildren(new Option('—',''),...values.map(x=>new Option(x,x)));
    select.value = value || '';
    select.disabled = !values.length;
  };
  const key = ()=>el('make').value+' '+el('model').value;
  const setModels = value=>set('model',fleet.get(el('make').value)||[],value);
  const setGen = value=>{
    set('gen',generations[key()]?.split(' ')||[],value);
    if(el('body').options.length && key().startsWith('BYD Seal') && key()!=='BYD Seal U')
      el('body').value=key().endsWith('Touring')?'Универсал':'Седан';
  };
  set('make',[...fleet.keys()].sort((a,b)=>a.localeCompare(b,'ru')),v?.make);
  setModels(v?.model); setGen(v?.gen);
  const year = new Date().getFullYear()+1;
  set('year',Array.from({length:year-1959},(_,i)=>String(year-i)),v?.year);
  set('body',Object.keys(carBodies),v?.body);
  set('paint',Object.keys(carPaint),v?.paint);
  let manual = !!raw && !v, draft = manual ? raw : '';
  const colors = Object.entries(carPaint).map(([name,hex])=>{
    const b = document.createElement('button');
    b.type='button'; b.style.backgroundColor=hex; b.setAttribute('aria-label',i18nText(name));
    b.onclick=()=>{el('paint').value=name; update()};
    el('colors').append(b); return [name,b];
  });
  function update() {
    if (!manual) input.value = el('model').value ? [key(),...['gen','year','body','paint'].map(id=>el(id).value)].filter(Boolean).join(' · ') : '';
    const car = input.value.trim();
    el('preview').innerHTML = car ? carArt(car,true)+'<strong data-notr>'+esc(manual?car:[key(),el('gen').value].filter(Boolean).join(' · '))+'</strong>' : '';
    for (const [name,b] of colors) b.setAttribute('aria-pressed',String(el('paint').value===name));
  }
  function mode() {
    el('catalog').hidden=manual;
    el('request').hidden=!manual;
    if(manual)el('label').value=draft||el('find').value;
    input.parentElement.hidden=!manual;
    if (manual) input.value=draft;
    el('mode').textContent=i18nText(manual?'Выбрать из каталога':'Нет моей машины');
    update();
  }
  el('mode').onclick=()=>{if(manual) draft=input.value; manual=!manual; mode()};
  input.oninput=()=>{el('label').value=input.value;update()};
  el('ask').onclick=()=>{
    el('label').value=el('find').value.trim();
    el('request').hidden=false;
    el('label').focus();
  };
  el('send').onclick=async()=>{
    const label=el('label').value.trim();
    if(!label)return el('label').focus();
    el('send').disabled=true;
    try{
      const result=await api('tr/model-request',{method:'POST',body:{label}});
      toast(result.duplicate?'Вы уже отправили запрос':'Запрос отправлен');
      el('request').hidden=true;
      if(!manual && !input.value){draft=label;manual=true;mode();el('request').hidden=true}
    }catch(e){toast(e.message)}finally{el('send').disabled=false}
  };
  el('catalog').onchange=e=>{
    if(e.target===el('body') && key().startsWith('BYD Seal') && key()!=='BYD Seal U'){
      if(el('body').value==='Универсал')setModels('Seal 6 DM-i Touring');
      else if(key().endsWith('Touring') && el('body').value==='Седан')setModels('Seal 6 DM-i');
    }
    if(e.target===el('make')) setModels();
    if(e.target===el('make')||e.target===el('model')) setGen();
    update();
  };
  el('find').oninput=()=>{
    const query=fleetKey(el('find').value).replace(/^лексус/,'lexus'), list=el('results');
    list.replaceChildren();
    el('ask').hidden=!query;
    el('request').hidden=true;
    if (!query) return;
    for(const [name,item] of fleetNames) {
      const matches=[name,item.make.replace('-Benz','')+item.model,...(carAliases[name]||[]).flatMap(label=>[label,item.make+' '+label])];
      if(!matches.some(label=>fleetKey(label).includes(query)))continue;
      const b=document.createElement('button');
      b.type='button'; b.textContent=name;
      b.onclick=()=>{el('make').value=item.make; setModels(item.model); setGen(); list.replaceChildren(); el('find').value=''; el('ask').hidden=el('request').hidden=true; update()};
      list.append(b);
    }
    if(!list.childElementCount) list.textContent=i18nText('Нет совпадений');
  };
  mode();
  return () => {
    if(input.value.trim()) return true;
    (manual?input:el(el('make').value?'model':'make')).focus();
    toast(i18nText('Укажите марку и модель'));
    return false;
  };
}
