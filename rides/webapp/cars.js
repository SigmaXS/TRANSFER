// Model names stay independent of UI language. Existing profiles use the same car string.
const fleetRows = `
Audi:A1,A2,A3,A4,A4 allroad,A5,A6,A6 allroad,A7,A8,Q2,Q3,Q4 e-tron,Q5,Q6 e-tron,Q7,Q8,e-tron,Q8 e-tron,e-tron GT,TT,R8,S3,S4,S5,S6,S7,S8,SQ5,SQ7,SQ8,RS3,RS4,RS5,RS6,RS7,RS Q8,RS Q3,S1,S2,SQ2,SQ6 e-tron,RS2,TT RS,TTS,A6 e-tron,Q5 Sportback,Q3 Sportback,A1 citycarver,Cabriolet,Coupe,Quattro,50,80,90,100,200,V8
Mercedes-Benz:A-Class,B-Class,C-Class,CLA,CLC,CLK,CLS,E-Class,S-Class,CL,SL,SLK,GLA,GLB,GLC,GLK,GLE,GL,GLS,ML,G-Class,R-Class,V-Class,Viano,Vito,Sprinter,Citan,Marco Polo,T-Class,EQV,EQA,EQB,EQC,EQE,EQS,190,124
BMW:1 Series,2 Series,3 Series,4 Series,5 Series,6 Series,7 Series,8 Series,X1,X2,X3,X4,X5,X6,X7,XM,M2,M3,M4,M5,M6,M8,i3,i4,i5,i7,i8,iX,iX1,iX3,Z4
Volkswagen:Golf,Golf Plus,Passat,Passat CC,CC,Polo,Jetta,Arteon,Bora,Caddy,Multivan,Caravelle,Transporter,Crafter,LT,Sharan,Touran,Tiguan,Touareg,T-Roc,T-Cross,Taigo,Amarok,ID.3,ID.4,ID.5,ID.6,ID.7,ID. Buzz,Beetle,Up,Taos
Toyota:Prius,Prius+,Prius Alpha,Camry,Corolla,Auris,Avensis,Yaris,Yaris Cross,Corolla Cross,C-HR,RAV4,Highlander,Land Cruiser,Land Cruiser Prado,Hilux,Sienna,Alphard,Verso,Proace,Proace Verso,Mirai,bZ4X,Venza,Aygo,Previa
Škoda:Octavia,Superb,Fabia,Rapid,Scala,Kodiaq,Karoq,Kamiq,Yeti,Roomster,Enyaq,Elroq,Praktik
Renault:Logan,Sandero,Duster,Lodgy,Clio,Megane,Scenic,Grand Scenic,Laguna,Talisman,Fluence,Symbol,Kangoo,Trafic,Master,Modus,Espace,Kadjar,Koleos,Captur,Arkana,Austral,Zoe
Dacia:Logan,Logan MCV,Sandero,Sandero Stepway,Duster,Lodgy,Dokker,Jogger,Spring,Bigster
Opel:Astra,Corsa,Vectra,Insignia,Zafira,Zafira Life,Meriva,Vivaro,Movano,Combo,Mokka,Grandland,Crossland,Omega,Antara
Ford:Focus,Fiesta,Fusion,Mondeo,Galaxy,S-Max,C-Max,Kuga,Escape,Explorer,Edge,Puma,Transit,Transit Custom,Tourneo Custom,Tourneo Connect,Mustang Mach-E,Ranger
Hyundai:Accent,Elantra,Sonata,Solaris,Getz,i10,i20,i30,i40,Tucson,Santa Fe,Kona,Ioniq,Ioniq 5,Ioniq 6,Staria,H-1,Starex,Creta,Palisade
Kia:Ceed,Rio,Optima,K5,Sportage,Sorento,Niro,Soul,Carens,Carnival,EV6,EV9,Stonic,Picanto,Seltos,Cerato
Nissan:Leaf,Qashqai,X-Trail,Juke,Note,Micra,Almera,Primera,Teana,Sentra,Rogue,Murano,Pathfinder,Patrol,NV200,Primastar,Ariya
Honda:Civic,Accord,CR-V,HR-V,Insight,Jazz,Fit,Odyssey,Pilot,Clarity
Mazda:2,3,5,6,CX-3,CX-30,CX-5,CX-7,CX-9,CX-60,CX-90
Lexus:CT,IS,ES,GS,LS,UX,NX,RX,GX,LX,TX
Peugeot:206,207,208,301,307,308,407,408,508,2008,3008,5008,Partner,Rifter,Expert,Traveller,Boxer
Citroën:C1,C2,C3,C4,C4 Picasso,Grand C4 Picasso,C5,C5 Aircross,Berlingo,Jumpy,SpaceTourer,Jumper
Fiat:500,500L,Tipo,Punto,Panda,Doblo,Scudo,Ducato,Freemont,Talento
Mitsubishi:Lancer,Outlander,ASX,Pajero,Eclipse Cross,Colt,L200
Chevrolet:Aveo,Cruze,Lacetti,Malibu,Volt,Bolt,Captiva,Orlando,Spark,Equinox,Trax
BYD:Song Plus DM-i,Song Plus EV,Song Pro,Seal,Seal U,Seal 06,Atto 3,Yuan Plus,Dolphin,Qin Plus,Han,Tang,Seagull,Song L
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
function fleetImage(v,big) {
  const art = v && fleetArt.get(v.key);
  if (!art || (v.gen && art.gen !== v.gen)) return '';
  const type = carBodies[v.body];
  const expected = ['sedan','sedan','suv','suv','sedan','van','van','sedan','sedan','suv','hatch','sedan','sedan','van','sedan','suv'][art.index];
  if (type && type !== expected && !(art.index===10 && v.body==='Лифтбек')) return '';
  const x = art.index%4, y = Math.floor(art.index/4);
  const fx = paintFilter(v.paint);
  return '<div aria-hidden="true" class="fleet-pic'+(big?' large':'')+'"><i style="background-position:'+x*100/3+'% '+[5.4,35.2,65.9,96.6][y]+'%;filter:'+fx+'"></i></div>';
}
function vehicleEditor(raw) {
  const v = readVehicle(raw);
  const root = $('#vehicle-editor'), input = $('#trf-car');
  const field = (label,id) => '<label class="field"><span>'+label+'</span><select id="vc-'+id+'"></select></label>';
  root.innerHTML = '<div id="vc-preview"></div><div id="vc-catalog">'+
    '<input type="search" id="vc-find" placeholder="Поиск марки или модели" autocomplete="off"><div id="vc-results"></div>'+
    '<div class="vc-grid">'+field('Марка','make')+field('Модель','model')+field('Поколение','gen')+field('Год','year')+field('Кузов','body')+field('Цвет','paint')+'</div>'+
    '<div id="vc-colors"></div></div><button type="button" id="vc-mode"></button>';
  const el = id=>root.querySelector('#vc-'+id);
  const set = (id,values,value) => {
    const select = el(id);
    select.replaceChildren(new Option('—',''),...values.map(x=>new Option(x,x)));
    select.value = value || '';
    select.disabled = !values.length;
  };
  const key = ()=>el('make').value+' '+el('model').value;
  const setModels = value=>set('model',fleet.get(el('make').value)||[],value);
  const setGen = value=>set('gen',generations[key()]?.split(' ')||[],value);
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
    input.parentElement.hidden=!manual;
    if (manual) input.value=draft;
    el('mode').textContent=i18nText(manual?'Выбрать из каталога':'Нет моей машины');
    update();
  }
  el('mode').onclick=()=>{if(manual) draft=input.value; manual=!manual; mode()};
  input.oninput=update;
  el('catalog').onchange=e=>{
    if(e.target===el('make')) setModels();
    if(e.target===el('make')||e.target===el('model')) setGen();
    update();
  };
  el('find').oninput=()=>{
    const query=fleetKey(el('find').value), list=el('results');
    list.replaceChildren();
    if (!query) return;
    for(const [name,item] of fleetNames) {
      if(!fleetKey(name).includes(query) && !fleetKey(item.make.replace('-Benz','')+item.model).includes(query)) continue;
      const b=document.createElement('button');
      b.type='button'; b.textContent=name;
      b.onclick=()=>{el('make').value=item.make; setModels(item.model); setGen(); list.replaceChildren(); el('find').value=''; update()};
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
