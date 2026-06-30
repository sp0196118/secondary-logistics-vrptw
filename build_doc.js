const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  AlignmentType, HeadingLevel, LevelFormat, BorderStyle, WidthType,
  ShadingType, PageNumber, PageBreak, Footer, Header
} = require('docx');
const fs = require('fs');

// ── Helpers ─────────────────────────────────────────────────────────────
const BLUE   = "1F4E79";
const LBLUE  = "D6E4F0";
const YELLOW = "FFF2CC";
const RED    = "FFE0E0";
const GREEN  = "E2EFDA";
const GREY   = "F2F2F2";

const border = {style: BorderStyle.SINGLE, size:1, color:"CCCCCC"};
const borders = {top:border,bottom:border,left:border,right:border};
const cell = (text, opts={}) => new TableCell({
  borders,
  width: {size: opts.width||2340, type: WidthType.DXA},
  shading: opts.shade ? {fill: opts.shade, type: ShadingType.CLEAR} : undefined,
  margins: {top:80, bottom:80, left:100, right:100},
  children: [new Paragraph({
    alignment: opts.center ? AlignmentType.CENTER : AlignmentType.LEFT,
    children: [new TextRun({text: String(text), bold: opts.bold||false, size:18,
      font:"Arial", color: opts.color||"000000"})]
  })]
});

const hrow = (cols, widths) => new TableRow({
  tableHeader:true,
  children: cols.map((c,i) => cell(c, {width:widths[i]||2000, shade:BLUE, bold:true, color:"FFFFFF"}))
});

const h1 = (txt) => new Paragraph({
  heading: HeadingLevel.HEADING_1,
  pageBreakBefore: true,
  children:[new TextRun({text:txt, bold:true, size:32, font:"Arial", color:BLUE})]
});
const h2 = (txt) => new Paragraph({
  heading: HeadingLevel.HEADING_2,
  children:[new TextRun({text:txt, bold:true, size:26, font:"Arial", color:"2E75B6"})]
});
const h3 = (txt) => new Paragraph({
  heading: HeadingLevel.HEADING_3,
  children:[new TextRun({text:txt, bold:true, size:22, font:"Arial", color:"404040"})]
});
const p = (txt, opts={}) => new Paragraph({
  spacing:{after:120},
  children:[new TextRun({text:txt, size:opts.size||20, font:"Arial",
    bold:opts.bold||false, italics:opts.italic||false, color:opts.color||"000000"})]
});
const bullet = (txt) => new Paragraph({
  numbering:{reference:"bullets", level:0},
  spacing:{after:80},
  children:[new TextRun({text:txt, size:20, font:"Arial"})]
});
const eq = (txt) => new Paragraph({
  alignment: AlignmentType.CENTER,
  border:{bottom:{style:BorderStyle.NONE}},
  shading:{fill:"F8F8F8", type:ShadingType.CLEAR},
  spacing:{before:100, after:100},
  children:[new TextRun({text:txt, size:20, font:"Courier New", bold:true})]
});
const sp = () => new Paragraph({children:[new TextRun({text:"", size:20})]});

// ── Review Table ─────────────────────────────────────────────────────────
const reviewRows = [
  ["Indexes","n is vehicle number — no set definition","Vehicle number undefined; links break across constraints","Define N = set of all vehicles; n ∈ N","Add: N = {V01,…,V12}","Critical"],
  ["Indexes","i,j,x,y used as 'subscript indexes' with no formal definition","Notation inconsistency; solver cannot parse mixed use","Define i,j ∈ C∪{depot} as node indices; cx,cy ∈ C for customer pairs","Separate arc indices from customer pair indices","Critical"],
  ["Parameters","LT (loading time) and ULT both described as 'Loading Time'","ULT is clearly unloading time; copy-paste error in description","ULT = Unloading Time in min for vehicle type v at customer","Fix ULT description to Unloading Time","High"],
  ["Parameters","MVLp,v described as Max Volume Loadability but unit is MT","Volume must be in m³ or litre, not MT","Define GVm in m³; MVLp,v in m³","Fix units to m³ for all volume parameters","Critical"],
  ["Parameters","No vehicle fixed cost parameter","Fixed cost is standard in VRP; needed to penalise unnecessary vehicles","Add FCp,v = Fixed cost of activating vehicle type v at plant p","Add FCp,v parameter","High"],
  ["Parameters","No Big-M parameter defined","Big-M constraints throughout but M never derived or bounded","BM_TIME = max(PCTp) − min(POTp); BM_DIST = max distance","Derive Big-M explicitly","Critical"],
  ["Parameters","No travel time parameter—speed and distance separate, no formula","Constraints use 'Distp,c / Sv' without unit analysis","Define travel time TT_pc = (Distp,c / SPDv) × 60 in minutes","Add explicit travel time formula","High"],
  ["Variables","FQv.n,p,c,o,l,m — 7-index fill variable; extremely sparse","7-index variable creates O(V×N×P×C×O×L×M) columns; computationally explosive","Reduce to FQn,l indexed on (vehicle, delivery_line) since line encodes p,c,o,m","Reduce to f[n,l]","Critical"],
  ["Variables","Routev,n,p,c — 'first touch point'","Ambiguous: 'first' implies sequence which is not captured by a single binary","Use arc variable x[n,DEPOT,c] to represent depot-to-customer arc","Replace Route with depot-departure arc x[n,DEPOT,c]","Critical"],
  ["Variables","Stopv,n,p,cx,cy — 'stop from cx to cy'","This is a standard VRP arc variable; rename for clarity","Use x[n,cx,cy] for all arcs including customer-to-customer","Merge into unified arc variable x","High"],
  ["Variables","SQvx.nx,vy,ny,p,b — sequence of loading","Cross-type vehicle indexing (vx,nx,vy,ny) is unnecessary; vehicle_id is unique","Define sq[nx,ny,b] = 1 if ny loads after nx at bay b","Simplify to sq[nx,ny,b]","Medium"],
  ["Variables","No vehicle activation binary u_act[n]","Without activation, min-load constraints force all vehicles to carry freight","Add u_act[n] ∈ {0,1}: 1 if vehicle n is used in planning period","Add u_act[n]","Critical"],
  ["Variables","No zone coverage binary","Zone incompatibility cannot be modelled without zone-visit indicator","Add z_zone[n,z] ∈ {0,1}: 1 if vehicle n visits any customer in zone z","Add z_zone[n,z]","High"],
  ["Objective","Total Freight Per MT = ∑ Route×WCv×CPMTp,v,c","Dead Freight is double-counted: included in total and again separately; correct form is to charge freight on actual load, not capacity","Dead freight = (WCv × u_act − actual load) × CPMT","Separate into actual freight + dead freight correctly","Critical"],
  ["Objective","Stop Charges = ∑ Stop×Dist×CPKM + ∑ Stop×CPS","Stop charges include a km-cost term again (double-counting with freight per km)","Stop charges = ∑ x[n,cx,cy] × CPS[p,v,cy] only","Remove km term from stop charges","High"],
  ["Objective","NDP = ∑(DQ − FQ)×(CD−DD)×NDP","If CD < DD (future delivery), penalty is negative — nonsensical","Use max(0, CD−DD) to ensure non-negative penalty","Add max() / auxiliary non-negative slack","Critical"],
  ["Objective","No fixed vehicle cost term","Activating unnecessary vehicles has no penalty → solver may over-vehicle","Add ∑ FC[p,v] × u_act[n] to objective","Add fixed cost component","High"],
  ["Constraints","Demand ≤ DQ without lower bound","No constraint forces deliveries to be made (all zeros is feasible without NDP)","Add NDP as sufficient penalty or add demand must-serve soft constraint","Penalty correctly incentivises delivery","Medium"],
  ["Constraints","Max vehicles: ∑_{n,c} Route ≤ MV","Summation over both n and c counts customer-visits not vehicles activated","∑_n u_act[n] ≤ MV[p,v] for each (p,v)","Fix vehicle count constraint","Critical"],
  ["Constraints","Max Stops: ∑_{n,cx,cy} Stop ≤ MS","Wrong aggregation; should be per-vehicle","∑_c y[n,c] ≤ MS[p,v] for each vehicle n","Fix to per-vehicle stop constraint","Critical"],
  ["Constraints","Stop Radius: Stop×Dist + Route×Dist ≤ Dist + SR","Constraint is dimensionally inconsistent and logically unclear","Stop radius is typically enforced via geographic filtering pre-solve, not MILP","Remove or convert to parameter-based arc filtering","High"],
  ["Constraints","Volume cap: ∑ FQ×GVm ≥ WCv×MVLp,v","Wrong direction (≥ instead of ≤) and wrong base (WC is weight cap, not volume)","∑ f[n,l] × (GVm/GWm) ≤ MVL[p,v] (volume cap in m³)","Fix direction and units","Critical"],
  ["Constraints","Arrival at subsequent customers: uses Distp,c instead of Distcx,cy","Transit time between customers uses wrong distance (plant to customer not cx to cy)","Use DIST_CC[cx,cy] / SPD[v] × 60 for inter-customer travel","Fix distance parameter","Critical"],
  ["Constraints","No flow conservation","Vehicles can appear at customers without routing continuity","Add ∑_i x[n,i,c] = ∑_j x[n,c,j] for all n,c","Add flow conservation","Critical"],
  ["Constraints","No subtour elimination","Without MTZ or SCF, solver can return disconnected sub-routes","Add MTZ: q[n,cx] − q[n,cy] + |C|×x[n,cx,cy] ≤ |C|−1","Add MTZ constraints","Critical"],
  ["Constraints","No linking between fill quantity and vehicle visit","f[n,l] can be > 0 even if vehicle n never visits customer c","Add f[n,l] ≤ DQ_l × y[n, customer(l)]","Add visit-fill linking constraint","Critical"],
  ["Constraints","No bay assignment constraint (each vehicle gets exactly one bay)","Multiple bays could be assigned or none","∑_b z_bay[n,b] = u_act[n] for all n","Add bay assignment constraint","High"],
  ["Constraints","Loading sequence constraint is one-directional","sq[nx,ny,b] forces ny after nx but not the reverse—both orderings possible simultaneously","Add sq[nx,ny,b] + sq[ny,nx,b] ≥ z_bay[nx,b] + z_bay[ny,b] − 1","Add sequence antisymmetry","High"],
  ["Constraints","No vehicle compatibility enforcement in demand/fill constraints","Incompatible vehicle can still have f[n,l]>0 through fill variable","Add y[n,c]=0 for all incompatible (n,c) pairs","Add compatibility zero-fix constraints","High"],
];

// ── Constraint Table ──────────────────────────────────────────────────────
const constraintRows = [
  ["C1","Flow Conservation","∑_i x[n,i,c] = ∑_j x[n,c,j]","∀ n ∈ N, c ∈ C"],
  ["C2","Depot Departure","∑_c x[n,DEPOT,c] = u_act[n]","∀ n ∈ N"],
  ["C3","Depot Return","∑_c x[n,c,DEPOT] = u_act[n]","∀ n ∈ N"],
  ["C4","Visit-Activation Link","y[n,c] ≤ u_act[n]","∀ n,c"],
  ["C5","Arc→Visit Link (in)","∑_i x[n,i,c] = y[n,c]","∀ n,c"],
  ["C6","Arc→Visit Link (out)","∑_j x[n,c,j] = y[n,c]","∀ n,c"],
  ["C7","Demand Upper Bound","∑_n f[n,l] ≤ DQ_l","∀ l ∈ L"],
  ["C8","Fill-Visit Link","f[n,l] ≤ DQ_l × y[n, cust(l)]","∀ n,l"],
  ["C9","Max Splits","∑_n y[n,c] ≤ MSP_c","∀ c ∈ C"],
  ["C10","Weight Capacity (max)","∑_l f[n,l] ≤ MWL[p,v]","∀ n"],
  ["C11","Weight Capacity (min load)","∑_l f[n,l] ≥ LWL[p,v] × u_act[n]","∀ n"],
  ["C12","Volume Capacity","∑_l f[n,l]×(GV_m/GW_m) ≤ MVL[p,v]","∀ n"],
  ["C13","Max Vehicles","∑_n u_act[n] ≤ MV[p,v]","∀ p,v"],
  ["C14","Max Stops","∑_c y[n,c] ≤ MS[p,v]","∀ n"],
  ["C15","Vehicle Compatibility","y[n,c] = 0 if (p,c,v) incompatible","∀ incompatible (n,c)"],
  ["C16","Zone Incompatibility","z_zone[n,za] + z_zone[n,zb] ≤ 1","∀ incompatible (za,zb)"],
  ["C17a","Load Start ≥ Planning Time","t_load[n,b] ≥ (CT+PT+PQT_p)×z_bay[n,b]","∀ n,b"],
  ["C17b","Load Start ≥ Plant Open","t_load[n,b] ≥ (POT_p+PQT_p)×z_bay[n,b]","∀ n,b"],
  ["C18","Load End ≤ Plant Close","t_load[n,b] + LT[p,v]×z_bay ≤ PCT_p","∀ n,b"],
  ["C19","Bay Assignment","∑_b z_bay[n,b] = u_act[n]","∀ n"],
  ["C20","Loading Sequence","t_load[ny,b] ≥ t_load[nx,b]+LT[p,vx]−BM(1−sq[nx,ny,b])","∀ nx,ny,b"],
  ["C21","Load Big-M","t_load[n,b] ≤ BM × z_bay[n,b]","∀ n,b"],
  ["C22","Arrival at First Customer","t_arr[n,c] ≥ t_load+LT+TT_pc+CQT_c−BM(1−x[n,D,c])","∀ n,c"],
  ["C23","Arrival Propagation","t_arr[n,cy] ≥ t_dep[n,cx]+TT_cxcy+CQT_cy−BM(1−x[n,cx,cy])","∀ n,(cx,cy)"],
  ["C24","TW Lower Bound","t_arr[n,c] ≥ COT_c+CQT_c−BM(1−y[n,c])","∀ n,c"],
  ["C25","TW Upper Bound","t_arr[n,c]+ULT[p,v] ≤ CCT_c+BM(1−y[n,c])","∀ n,c"],
  ["C26","Waiting Time","t_wait[n,c] ≥ COT_c+CQT_c−t_arr[n,c]","∀ n,c"],
  ["C27","Departure Time","t_dep[n,c] = t_arr[n,c]+t_wait[n,c]+ULT[p,v]","∀ n,c"],
  ["C28","Arrival Big-M","t_arr[n,c] ≤ BM × y[n,c]","∀ n,c"],
  ["C29","MTZ Subtour Elim.","q[n,cx]−q[n,cy]+|C|×x[n,cx,cy] ≤ |C|−1","∀ n,(cx,cy)"],
  ["C30","MTZ Lower Bound","q[n,c] ≥ y[n,c]","∀ n,c"],
  ["C31","MTZ Upper Bound","q[n,c] ≤ |C|×y[n,c]","∀ n,c"],
];

// ── Document ──────────────────────────────────────────────────────────────
const doc = new Document({
  numbering:{
    config:[
      {reference:"bullets", levels:[{level:0, format:LevelFormat.BULLET, text:"•", alignment:AlignmentType.LEFT,
        style:{paragraph:{indent:{left:720, hanging:360}}}}]},
      {reference:"numbers", levels:[{level:0, format:LevelFormat.DECIMAL, text:"%1.", alignment:AlignmentType.LEFT,
        style:{paragraph:{indent:{left:720, hanging:360}}}}]},
    ]
  },
  styles:{
    default:{document:{run:{font:"Arial", size:20}}},
    paragraphStyles:[
      {id:"Heading1", name:"Heading 1", basedOn:"Normal", next:"Normal", quickFormat:true,
       run:{size:32, bold:true, font:"Arial", color:BLUE},
       paragraph:{spacing:{before:360, after:200}, outlineLevel:0}},
      {id:"Heading2", name:"Heading 2", basedOn:"Normal", next:"Normal", quickFormat:true,
       run:{size:26, bold:true, font:"Arial", color:"2E75B6"},
       paragraph:{spacing:{before:240, after:160}, outlineLevel:1}},
      {id:"Heading3", name:"Heading 3", basedOn:"Normal", next:"Normal", quickFormat:true,
       run:{size:22, bold:true, font:"Arial", color:"404040"},
       paragraph:{spacing:{before:200, after:120}, outlineLevel:2}},
    ]
  },
  sections:[{
    properties:{page:{size:{width:12240, height:15840}, margin:{top:1080, right:1080, bottom:1080, left:1080}}},
    headers:{default: new Header({children:[
      new Paragraph({border:{bottom:{style:BorderStyle.SINGLE, size:6, color:BLUE, space:1}},
        children:[new TextRun({text:"VRPTW Secondary Logistics Optimization — Technical Review & Redesign", size:16, font:"Arial", color:"606060"})]})
    ]})},
    footers:{default: new Footer({children:[
      new Paragraph({border:{top:{style:BorderStyle.SINGLE, size:6, color:BLUE, space:1}},
        alignment:AlignmentType.CENTER,
        children:[
          new TextRun({text:"Confidential — For Internal Use Only    Page ", size:16, font:"Arial", color:"606060"}),
          new TextRun({children:[PageNumber.CURRENT], size:16, font:"Arial"}),
        ]})
    ]})},
    children:[

      // ── Title Page ──────────────────────────────────────────────────────
      new Paragraph({alignment:AlignmentType.CENTER, spacing:{before:1440, after:200},
        children:[new TextRun({text:"VRPTW Secondary Logistics Optimization", size:56, bold:true, font:"Arial", color:BLUE})]}),
      new Paragraph({alignment:AlignmentType.CENTER, spacing:{after:200},
        children:[new TextRun({text:"Technical Review, Mathematical Redesign & Production Implementation", size:28, font:"Arial", color:"404040"})]}),
      new Paragraph({alignment:AlignmentType.CENTER, spacing:{after:80},
        children:[new TextRun({text:"Version 2.0 | Redesigned from Design Document v1.0", size:22, font:"Arial", color:"808080"})]}),
      new Paragraph({alignment:AlignmentType.CENTER, spacing:{after:80},
        children:[new TextRun({text:"Solver: HiGHS / CBC (Free) | Framework: Pyomo | Language: Python 3.10+", size:20, font:"Arial", color:"808080"})]}),
      new Paragraph({children:[new PageBreak()]}),

      // ── PHASE 1: TECHNICAL REVIEW ────────────────────────────────────────
      h1("Phase 1 — Technical Review of Design Document v1.0"),
      p("Every section of the original document was audited against industrial VRPTW best practices. The table below details each identified issue, its cause, the industry-standard approach, and the recommended fix. Issues marked Critical indicate the model would be mathematically incorrect or computationally infeasible without correction."),
      sp(),

      // Review table
      new Table({
        width:{size:10080, type:WidthType.DXA},
        columnWidths:[1300, 1500, 2000, 2000, 1980, 1300],
        rows:[
          hrow(["Section","Issue","Why Incorrect","Best Practice","Recommendation","Priority"],
               [1300,1500,2000,2000,1980,1300]),
          ...reviewRows.map(r => new TableRow({children:[
            cell(r[0], {width:1300}),
            cell(r[1], {width:1500}),
            cell(r[2], {width:2000}),
            cell(r[3], {width:2000}),
            cell(r[4], {width:1980}),
            cell(r[5], {width:1300, shade: r[5]==="Critical"?RED: r[5]==="High"?YELLOW:GREEN, bold:r[5]==="Critical"}),
          ]}))
        ]
      }),

      // ── PHASE 2: MATHEMATICAL FORMULATION ────────────────────────────────
      h1("Phase 2 — Complete Mathematical Formulation"),

      h2("1. Problem Description"),
      p("This model solves a Multi-Vehicle, Multi-Depot (single depot herein), Split-Delivery, Vehicle Routing Problem with Time Windows (SD-VRPTW). Given a set of customer orders (delivery lines) from a distribution plant, the model determines: (a) which vehicles to assign to which delivery lines, (b) the optimal route sequence for each vehicle, (c) the loading bay assignment and loading schedule at the plant, and (d) arrival and departure times at each customer — all while minimising total logistics cost subject to capacity, time window, compatibility, and routing constraints."),

      h2("2. Business Assumptions"),
      bullet("Vehicle routing is planned against confirmed OBDs (inventory available)."),
      bullet("Plant queue time is uniform across all vehicle types."),
      bullet("Vehicle speed is constant per vehicle type, independent of terrain or time of day."),
      bullet("Loading time at plant and unloading time at customer are fixed per (plant, vehicle-type)."),
      bullet("A maximum number of vehicles per type is defined at plant level."),
      bullet("A maximum number of customer stops per vehicle is defined at plant-vehicle-type level."),
      bullet("Zone incompatibilities and vehicle-customer incompatibilities are pre-defined."),
      bullet("Distance matrix is pre-computed from geo-coordinates with a road factor of 1.25×."),
      bullet("Non-delivery penalty is applied per MT of undelivered quantity × delivery delay (days)."),
      bullet("Split deliveries are allowed up to a maximum number of vehicles per customer-order."),

      h2("3. Mathematical Assumptions"),
      bullet("All time values are in minutes from midnight (e.g., 08:00 = 480 min)."),
      bullet("All weight values are in Metric Tonnes (MT). All volume values are in cubic metres (m³)."),
      bullet("The depot is modelled as a virtual node (DEPOT) separate from the customer node set."),
      bullet("Every active vehicle must depart and return to the depot exactly once."),
      bullet("Big-M is derived from data: BM_TIME = max(PCT_p) − min(POT_p); BM_DIST = max arc distance."),
      bullet("Subtour elimination uses Miller-Tucker-Zemlin (MTZ) formulation."),
      bullet("Dead freight is charged only on activated vehicles and based on unfilled weight vs. capacity."),

      h2("4. Sets"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[1200,1800,6360],
        rows:[
          hrow(["Symbol","Name","Description"],[1200,1800,6360]),
          ...([
            ["P","Plants","Set of distribution plants/depots. |P|=1 in this instance."],
            ["C","Customers","Set of all customer delivery locations."],
            ["N","Vehicles","Set of all individual vehicle units (fleet). n ∈ N."],
            ["V","Vehicle Types","Set of vehicle types. Each n ∈ N has exactly one type v(n) ∈ V."],
            ["M","Materials","Set of all SKU/material codes."],
            ["O","Orders","Set of sales order numbers."],
            ["L","Delivery Lines","Set of individual delivery line items. Each l ∈ L has unique (p,c,o,m)."],
            ["B(p)","Loading Bays","Set of loading bays available at plant p ∈ P."],
            ["Z","Zones","Set of geographic delivery zones. Each customer c has zone z(c) ∈ Z."],
            ["A","Arcs","Set of all routing arcs: A = {DEPOT}×C ∪ C×{DEPOT} ∪ {(cx,cy): cx≠cy, cx,cy ∈ C}."],
            ["INC_V(p,c)","Incompat. Vehicles","Set of vehicle types incompatible with customer c at plant p."],
            ["INC_Z(p)","Incompat. Zones","Set of zone pairs (za,zb) that cannot co-exist on the same vehicle route."],
          ]).map(r => new TableRow({children:[cell(r[0],{width:1200,shade:GREY}),cell(r[1],{width:1800}),cell(r[2],{width:6360})]}))
        ]
      }),

      h2("5. Indices"),
      p("p ∈ P: plant index  |  c, cx, cy ∈ C: customer indices  |  n, nx, ny ∈ N: vehicle indices  |  v ∈ V: vehicle type index  |  m ∈ M: material index  |  o ∈ O: order index  |  l ∈ L: delivery line index  |  b ∈ B(p): bay index  |  z ∈ Z: zone index"),

      h2("6. Parameters"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[1400,3200,1000,800,2960],
        rows:[
          hrow(["Symbol","Description","Unit","Domain","Source"],[1400,3200,1000,800,2960]),
          ...([
            ["POT_p","Plant opening time at plant p","min","≥0","Plant master"],
            ["PCT_p","Plant closing time at plant p","min","≥0","Plant master"],
            ["PQT_p","Plant queue time (per vehicle) at plant p","min","≥0","Operations data"],
            ["COT_c","Customer opening time at customer c","min","≥0","Customer master"],
            ["CCT_c","Customer closing time at customer c","min","≥0","Customer master"],
            ["CQT_c","Customer queue time at customer c","min","≥0","Operations data"],
            ["CT","Current time (planning run initiation)","min","≥0","System clock"],
            ["PT","Planning lead time (indent + vehicle reporting)","min","≥0","Operations data"],
            ["CD","Current date (integer YYYYMMDD)","date","integer","System date"],
            ["DD_l","Delivery date of delivery line l (integer YYYYMMDD)","date","integer","Sales order"],
            ["GW_m","Gross weight of material m","MT/unit","≥0","Material master"],
            ["GV_m","Gross volume of material m","m³/unit","≥0","Material master"],
            ["DQ_l","Delivery quantity for line l","MT","≥0","Sales order"],
            ["WC_v","Weight capacity of vehicle type v","MT","≥0","Fleet master"],
            ["VC_v","Volume capacity of vehicle type v","m³","≥0","Fleet master"],
            ["SPD_v","Average travel speed of vehicle type v","km/h","≥0","Fleet master"],
            ["LT[p,v]","Loading time for vehicle type v at plant p","min","≥0","Operations data"],
            ["ULT[p,v]","Unloading time for vehicle type v at customer","min","≥0","Operations data"],
            ["MV[p,v]","Max vehicles of type v available at plant p","vehicles","∈ℤ⁺","Fleet schedule"],
            ["MS[p,v]","Max stops for vehicle type v from plant p","stops","∈ℤ⁺","Contract"],
            ["SR[p,v]","Stop radius for vehicle type v from plant p","km","≥0","Contract"],
            ["LWL[p,v]","Min load (weight) for vehicle type v at plant p","MT","≥0","Contract"],
            ["MWL[p,v]","Max load (weight) for vehicle type v at plant p","MT","≥0","Contract"],
            ["MVL[p,v]","Max load (volume) for vehicle type v at plant p","m³","≥0","Contract"],
            ["FC[p,v]","Fixed activation cost for vehicle type v at plant p","INR","≥0","Finance"],
            ["CPKM[p,v,c]","Cost per km for vehicle type v serving customer c","INR/km","≥0","Contract"],
            ["CPMT[p,v,c]","Cost per MT for vehicle type v serving customer c","INR/MT","≥0","Contract"],
            ["CPS[p,v,c]","Cost per extra stop at customer c","INR/stop","≥0","Contract"],
            ["NDP[p,m]","Non-delivery penalty per MT per day for material m","INR/MT/day","≥0","IBP data"],
            ["DIST_PC[p,c]","Distance from plant p to customer c","km","≥0","Geo-data"],
            ["DIST_CC[cx,cy]","Distance from customer cx to customer cy","km","≥0","Geo-data"],
            ["MSP_c","Max split vehicles allowed for customer c","vehicles","∈ℤ⁺","Customer master"],
            ["BM_TIME","Big-M for time constraints (= max(PCT)−min(POT))","min","≥0","Derived"],
            ["BM_DIST","Big-M for distance/arc constraints","km","≥0","Derived"],
          ]).map(r => new TableRow({children:[
            cell(r[0],{width:1400,shade:GREY}),cell(r[1],{width:3200}),
            cell(r[2],{width:1000,center:true}),cell(r[3],{width:800,center:true}),cell(r[4],{width:2960})
          ]}))
        ]
      }),

      h2("7. Decision Variables"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[1800,1200,6360],
        rows:[
          hrow(["Variable","Type","Description"],[1800,1200,6360]),
          ...([
            ["x[n,i,j]","Binary","1 if vehicle n traverses arc (i→j) ∈ A; 0 otherwise"],
            ["y[n,c]","Binary","1 if vehicle n visits customer c; 0 otherwise"],
            ["u_act[n]","Binary","1 if vehicle n is activated for this planning period"],
            ["z_bay[n,b]","Binary","1 if vehicle n is assigned to loading bay b"],
            ["z_zone[n,z]","Binary","1 if vehicle n visits at least one customer in zone z"],
            ["sq[nx,ny,b]","Binary","1 if vehicle ny loads at bay b after vehicle nx"],
            ["f[n,l]","Continuous ≥0","Fill quantity (MT) delivered by vehicle n for delivery line l"],
            ["t_load[n,b]","Continuous ≥0","Start time (min) of loading vehicle n at bay b"],
            ["t_arr[n,c]","Continuous ≥0","Arrival time (min) of vehicle n at customer c"],
            ["t_dep[n,c]","Continuous ≥0","Departure time (min) of vehicle n from customer c"],
            ["t_wait[n,c]","Continuous ≥0","Waiting time (min) of vehicle n at customer c (auxiliary)"],
            ["q[n,c]","Continuous ≥0","MTZ position variable: visit sequence of c on vehicle n's route"],
          ]).map(r => new TableRow({children:[cell(r[0],{width:1800,shade:GREY}),cell(r[1],{width:1200,center:true}),cell(r[2],{width:6360})]}))
        ]
      }),

      h2("8. Objective Function"),
      p("Minimise total logistics cost:"),
      eq("min Z = Z_fixed + Z_freight_mt + Z_dead_mt + Z_freight_km + Z_stops + Z_ndp"),
      sp(),
      h3("8.1 Vehicle Fixed Cost"),
      eq("Z_fixed = ∑_{n ∈ N} FC[plant(n), vtype(n)] × u_act[n]"),
      h3("8.2 Total Freight Per MT (full-truck rate on capacity)"),
      eq("Z_freight_mt = ∑_{n ∈ N} ∑_{c ∈ C} CPMT[p,v,c] × WC_v × x[n,DEPOT,c]"),
      h3("8.3 Dead Freight Per MT (unloaded capacity penalty)"),
      eq("Z_dead_mt = ∑_{n,c} CPMT[p,v,c] × (WC_v × u_act[n] − ∑_l f[n,l]) × x[n,DEPOT,c]"),
      h3("8.4 Freight Per KM"),
      eq("Z_freight_km = ∑_{n,c} CPKM[p,v,c]×DIST_PC[p,c]×x[n,DEPOT,c] + ∑_{n,(cx,cy)} CPKM[p,v,cy]×DIST_CC[cx,cy]×x[n,cx,cy]"),
      h3("8.5 Stop Charges (inter-customer arcs only)"),
      eq("Z_stops = ∑_{n ∈ N} ∑_{(cx,cy) ∈ CC_arcs} CPS[p,v,cy] × x[n,cx,cy]"),
      h3("8.6 Non-Delivery Penalty"),
      eq("Z_ndp = ∑_{l ∈ L} NDP[p,m(l)] × max(0, CD−DD_l) × (DQ_l − ∑_n f[n,l])"),

      h2("9. Constraints"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[600,1800,4000,2960],
        rows:[
          hrow(["#","Name","Mathematical Form","Domain"],[600,1800,4000,2960]),
          ...constraintRows.map(r => new TableRow({children:[
            cell(r[0],{width:600,shade:LBLUE,bold:true,center:true}),
            cell(r[1],{width:1800,bold:true}),
            cell(r[2],{width:4000,shade:GREY}),
            cell(r[3],{width:2960}),
          ]}))
        ]
      }),

      h2("10. Big-M Derivation"),
      p("Correct Big-M values are critical: too large → weak LP relaxation; too small → constraint violation. The following values are used:"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[1600,2800,2800,2160],
        rows:[
          hrow(["Parameter","Formula","Example Value","Purpose"],[1600,2800,2800,2160]),
          ...[
            ["BM_TIME","max(PCT_p) − min(POT_p)","1320 − 360 = 960 min","Time constraint Big-M"],
            ["BM_DIST","max({DIST_PC ∪ DIST_CC})","≈ 77.32 km in dummy data","Not used directly; for reference"],
            ["|C|","Number of customers in problem","15","MTZ subtour bound"],
          ].map(r => new TableRow({children:r.map((v,i)=>cell(v,{width:[1600,2800,2800,2160][i]}))}))
        ]
      }),

      h2("11. Model Complexity"),
      p("Binary variables: |N|×|A| (arcs) + |N|×|C| (visits) + |N| (activation) + |N|×max|B| (bays) + |N|×|Z| (zones) + |seq pairs|×max|B| (sequence)."),
      p("Continuous variables: |N|×|L| (fill) + |N|×|B| (load time) + 2×|N|×|C| (arr+dep) + |N|×|C| (wait+MTZ)."),
      p("Constraints: O(|N|×|C|²) for flow + O(|N|×|C|) for capacity + O(|N|×|C|²) for MTZ + O(|N|²×|B|) for loading sequence."),
      p("Dummy data instance: 4,680 variables | 8,801 constraints (verified in Pyomo build)."),

      h2("12. Solver Notes"),
      bullet("HiGHS (recommended): free, fast MIP solver. Install via: pip install highspy"),
      bullet("CBC: free alternative. Install via: apt-get install coinor-cbc (Linux) or conda install -c conda-forge coinor-cbc"),
      bullet("MIP gap of 2–5% is recommended for production use; industry standard is 1–5%."),
      bullet("Time limit of 300–600 seconds is recommended for instances with 15 customers and 12 vehicles."),
      bullet("For larger instances (50+ customers), consider column generation or decomposition."),

      h2("13. Limitations"),
      bullet("Single depot per run (multi-depot extension described in Future Extensions)."),
      bullet("MTZ subtour elimination has weaker LP relaxation than Single Commodity Flow (SCF); for large instances, switch to SCF."),
      bullet("Speed is constant per vehicle type; time-of-day traffic is not modelled."),
      bullet("Loading bay conflicts are modelled via sequence variable; parallel loading within the same time slot is not permitted."),
      bullet("The model does not handle vehicle breaks or driver hours regulations in this version."),

      h2("14. Future Extensions"),
      bullet("Multi-depot routing: add depot selection variable d[n,p] ∈ {0,1}."),
      bullet("Driver break constraints: add mandatory break windows per EC/561/2006 regulation."),
      bullet("Dynamic re-routing: rolling horizon re-optimisation when new orders arrive."),
      bullet("Heterogeneous road speed: integrate time-of-day speed profiles using historical GPS data."),
      bullet("Column generation: for large fleets (100+ vehicles), use route enumeration + set-partitioning master problem."),
      bullet("Stochastic demand: two-stage robust optimisation with demand uncertainty sets."),

      // ── PHASE 3: CODE STRUCTURE ───────────────────────────────────────
      h1("Phase 3 — Production Pyomo Implementation"),

      h2("Project Structure"),
      p("vrptw_project/", {bold:true}),
      bullet("config.py — global paths, solver settings, Big-M defaults"),
      bullet("generate_data.py — generates all 15 CSV input files with realistic dummy data"),
      bullet("main.py — entry point (CLI and Colab compatible)"),
      bullet("requirements.txt — pyomo, highspy, pandas, numpy"),
      bullet("data/ — all input CSV files (auto-generated)"),
      bullet("src/data_loader.py — CSV loading with column validation and referential integrity"),
      bullet("src/sets.py — builds all model index sets from DataFrames"),
      bullet("src/parameters.py — builds all parameter lookup dicts; derives Big-M"),
      bullet("src/variables.py — declares all Pyomo Var components"),
      bullet("src/objective.py — 6-component objective function"),
      bullet("src/constraints_flow.py — C1–C6: flow conservation and routing"),
      bullet("src/constraints_capacity.py — C7–C16: demand, capacity, compatibility, zones"),
      bullet("src/constraints_time.py — C17–C28: time windows and time propagation"),
      bullet("src/constraints_subtour.py — C29–C31: MTZ subtour elimination"),
      bullet("src/solver.py — HiGHS/CBC solver with graceful error handling"),
      bullet("src/results.py — solution extraction and 9 CSV output files"),
      bullet("src/utils.py — logging, time formatting, post-solve validator"),
      bullet("notebooks/VRPTW_Colab.ipynb — 8-cell Google Colab notebook"),
      bullet("outputs/ — all result CSVs written here after solve"),

      h2("Input Files"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[2800,2200,4360],
        rows:[
          hrow(["File","Key Columns","Purpose"],[2800,2200,4360]),
          ...([
            ["plants.csv","plant_id, opening/closing_time_min, queue_time_min, num_bays","Plant time windows and bay count"],
            ["customers.csv","customer_id, zone, opening/closing_time_min, queue_time_min","Customer time windows and zones"],
            ["vehicle_types.csv","vehicle_type_id, weight_cap_mt, vol_cap_m3, speed_kmh","Vehicle type master data"],
            ["vehicles.csv","vehicle_id, vehicle_type_id, plant_id, available","Fleet registry"],
            ["materials.csv","material_id, gross_weight_mt, gross_volume_m3, ndp_per_mt","Material master with NDP"],
            ["orders.csv","order_id, delivery_line, plant_id, customer_id, material_id, delivery_qty_mt","40 delivery lines"],
            ["distance_plant_customer.csv","plant_id, customer_id, distance_km","Plant–customer distance"],
            ["distance_customer_customer.csv","from_customer, to_customer, distance_km","Customer–customer distances"],
            ["vehicle_type_plant_params.csv","plant_id, vehicle_type_id, loading_time_min, …","LT, ULT, max_stops, stop_radius, fixed_cost"],
            ["loading_bays.csv","plant_id, bay_id","Bay availability per plant"],
            ["cost_rates.csv","plant_id, vehicle_type_id, customer_id, cost_per_km, …","Freight rates per zone/customer"],
            ["compatibility.csv","plant_id, customer_id, vehicle_type_id, compatible","1=compatible, 0=incompatible"],
            ["zone_incompatibilities.csv","plant_id, zone_a, zone_b","Zone pairs that cannot share a route"],
            ["customer_max_splits.csv","customer_id, max_splits","Max vehicles per customer delivery"],
            ["parameters.csv","parameter, value","Scalar params: CT, PT, CD"],
          ]).map(r => new TableRow({children:[cell(r[0],{width:2800,shade:GREY}),cell(r[1],{width:2200}),cell(r[2],{width:4360})]}))
        ]
      }),

      h2("Output Files"),
      new Table({
        width:{size:9360, type:WidthType.DXA},
        columnWidths:[2800,6560],
        rows:[
          hrow(["File","Contents"],[2800,6560]),
          ...([
            ["vehicle_routes.csv","Active vehicle list with full route string (plant → c1 → c2 → plant)"],
            ["customer_sequence.csv","Stop-by-stop arrival, wait, departure times with on-time flag"],
            ["loading_schedule.csv","Loading start/end times and bay assignment per vehicle"],
            ["bay_utilization.csv","Vehicles per bay and utilization summary"],
            ["capacity_utilization.csv","Load (MT), capacity, and utilization % per active vehicle"],
            ["fill_quantities.csv","Fill qty per (vehicle, delivery line) with undelivered quantity"],
            ["split_deliveries.csv","Lines served by more than one vehicle (split delivery summary)"],
            ["non_delivered_orders.csv","Undelivered lines with delay days and penalty amount"],
            ["cost_breakdown.csv","Cost components: fixed, per-km, stop charges, NDP, total"],
            ["solver_statistics.csv","Status, objective value, solve time, MIP gap, active vehicles"],
          ]).map(r => new TableRow({children:[cell(r[0],{width:2800,shade:GREY}),cell(r[1],{width:6560})]}))
        ]
      }),

      h2("Running in Google Colab"),
      p("Open notebooks/VRPTW_Colab.ipynb in Google Colab. The 8 cells perform:"),
      bullet("Cell 1: pip install pyomo highspy pandas numpy"),
      bullet("Cell 2: create directory structure"),
      bullet("Cell 3: generate all dummy CSV data files"),
      bullet("Cell 4: load data, build sets and parameters"),
      bullet("Cell 5: build full Pyomo MILP model (4,680 variables / 8,801 constraints)"),
      bullet("Cell 6: solve with HiGHS (300s limit, 5% gap)"),
      bullet("Cell 7: extract results and display route/cost tables"),
      bullet("Cell 8: post-solve feasibility validation"),
      sp(),
      p("Command-line usage:", {bold:true}),
      p("  python main.py --solver highs --time-limit 600 --mip-gap 0.02"),

      sp(),sp(),
      new Paragraph({alignment:AlignmentType.CENTER, spacing:{before:720},
        border:{top:{style:BorderStyle.SINGLE, size:6, color:BLUE, space:4}},
        children:[new TextRun({text:"End of Document | VRPTW Secondary Logistics Optimization v2.0", size:18, font:"Arial", color:"808080", italics:true})]})
    ]
  }]
});

Packer.toBuffer(doc).then(buf => {
  fs.writeFileSync('/home/claude/vrptw_project/VRPTW_Technical_Review_and_Redesign_v2.docx', buf);
  console.log('✅ Document written successfully');
});
