import re, yaml
ARENAS = {
"Oncology": [
("PD-1xVEGF bispecifics","MRK · PFE (3SBio) · BMY/BNTX","SMMT · Akeso · TIL"),
("Antibody-drug conjugates","AZN/Daiichi · PFE · MRK · GILD · ABBV · LLY","ZYME · IDYA · WHWK · Kelun-Biotech · Duality Bio"),
("RAS & precision orals","AMGN · BMY · LLY","RVMD · NUVL · ERAS · CELC · BDTX"),
("Cell therapy & T-cell engagers","GILD (Kite) · BMY · JNJ · AMGN · REGN","LEGN · ACLX · AUTL · ALLO · IMCR · JANX · VIR"),
("Radiopharma","NVS · LLY · BMY · AZN","LNTH · CATX · TLX (Telix)"),
("Checkpoints, vaccines & oncolytics","MRK · REGN · MRNA · BNTX","REPL · IOVA · IBRX · CGON · ONCR"),
("Lung (NSCLC)","MRK · AZN · JNJ (Rybrevant)","SMMT · RVMD · NUVL · BDTX · Dizal"),
("Breast (HR+, HER2)","LLY · AZN · PFE · NVS","CELC · OLMA · ARVN · RLAY"),
("Heme (myeloma, AML, lymphoma)","JNJ · ABBV · BMY · ONC (BeOne) · GMAB","ACLX · KURA · SNDX · LEGN · GERN"),
("Prostate & bladder","NVS · JNJ · PFE · AZN","CGON · URGN · JANX · LNTH"),
("GI & pancreatic","AZN · MRK · JAZZ","RVMD · ZYME · RCUS · SMMT"),
("Ovarian & other solid tumors","LLY · ABBV (Elahere) · MRK","EXEL · CORT · ZYME"),
],
"Cardiovascular devices": [
("TAVR & structural heart","EW · MDT · ABT","AVR (Anteris) · JenaValve"),
("EP / pulsed field ablation","BSX (Farapulse) · MDT (Affera) · JNJ · ABT","PLSE · Kardium · Field Medical"),
("Left atrial appendage closure","BSX (Watchman) · ABT (Amulet)","ATRC · Conformal"),
("Thrombectomy & neurovascular","BSX · SYK (Inari) · JNJ (Shockwave)","PEN · TFX · Imperative Care"),
("Renal denervation","MDT · BSX","Recor · SoniVie"),
("Imaging & monitoring","GEHC · Siemens Healthineers · PHG · DHR","IRTC · BFLY · HYPR"),
("Heart failure & transplant","ABT · JNJ (Impella)","TMDX · CVRX · AORT"),
("Hospital & critical care","BDX · BAX","TFX · ICUI"),
],
"Neuro, psychiatry & eye": [
("MDD / treatment-resistant depression","JNJ (Spravato) · ABBV","DFTX · CMPS · AXSM · SUPN · ATAI · GHRS"),
("Schizophrenia & bipolar","BMY (Cobenfy) · ABBV · TEVA","NBIX · ALKS · RAPP · LB Pharma"),
("Alzheimer's & Parkinson's","LLY · BIIB/Eisai · Roche","ACAD · PRTA · DNLI · ANVS · VYGR"),
("Epilepsy, tremor & sleep","LLY (Centessa) · TAK","XENE · PRAX · ALKS · HRMY · JAZZ"),
("Neuromodulation","MDT · BSX · ABT","LIVN · INSP · NPCE"),
("Pain & nerve repair","VRTX (Journavx)","AXGN · LXRX"),
("Neuromuscular & rare neuro","BIIB · NVS (Avidity) · Roche","SRPT · IONS · DYN · SRRK · PTCT"),
("Ophthalmology","REGN · BIIB (Apellis) · Roche","GKOS · OCGN · EYPT · OCUL · KOD"),
],
"Cardiometabolic, obesity & pulmonary": [
("Obesity: incretins","LLY · NVO · AMGN · PFE (Metsera) · Roche","VKTX · GPCR · ZEAL · ALT"),
("Obesity: amylin & muscle","NVO · Roche · REGN · AZN","SRRK · WVE · Kailera · Verdiva"),
("Diabetes drugs & insulin","LLY · NVO · SNY · VRTX","MNKD · SANA"),
("Lipids & Lp(a)","AMGN · NVS · LLY · MRK · AZN","ESPR · ARWR · IONS · NAMS"),
("Hypertension drugs","AZN · ALNY/Roche","MLYS"),
("HCM & ATTR cardiomyopathy","BMY · ALNY · PFE","CYTK · BBIO · NTLA · EWTX"),
("MASH & liver","NVO (Akero) · Roche (89bio) · LLY · GSK","MDGL · ALT · IVA"),
("Pulmonary hypertension","MRK (Winrevair) · UTHR","MNKD · LQDA · GOSS · KROS"),
],
"Immunology & inflammation": [
("Oral IL-23 & TYK2","JNJ (Icotyde) · GILD · BMY · TAK","PTGX · ALMS"),
("TL1A & IBD","MRK · Roche · SNY/TEVA · ABBV","SYRE · ABVX · XNCR"),
("Type 2 / STAT6","REGN/SNY · GILD","KYMR · NRIX · APGE · UPB"),
("FcRn, B-cell & autoimmune CAR-T","ARGX · JNJ · UCB","IMVT · TGTX · CABA · KYTX · CGEM"),
("Plasma & immunoglobulins","CSL · TAK · GRFS","ADMA"),
("IL-17 & dermatology","UCB · LLY · ABBV · NVS","MLTX · ARQT"),
("IgA nephropathy & renal","VRTX · NVS · OTSKY","VERA · TVTX"),
("Respiratory inflammation","SNY/REGN · AZN · MRK · INSM","UPB · APGE"),
],
"Specialty medtech, genetic medicine & tools": [
("Diabetes tech","ABT · DXCM · PODD · MiniMed","TNDM · BBNX · SENS"),
("Robotics & ortho","ISRG · SYK · MDT · ZBH","GMED · PRCT · SIBN"),
("Aesthetics & breast implants","ABBV (Allergan) · Galderma","ESTA · INMD · EOLS"),
("Wound care & regenerative","SNN · SOLV","MDXG · ORGO"),
("Gene editing & genetic medicine","VRTX · ALNY","CRSP · BEAM · NTLA · ARWR · SRPT · PRME"),
("Tools & diagnostics","TMO · DHR · ILMN · A","TEM · NTRA · GH · TWST · RVTY"),
],
}
COVERAGE = {"GEHC","BSX","MDT","EW","LIVN","MNKD","AXGN","ADMA","ESTA","GKOS","PLSE","MDXG","TFX","OCGN","ONCR"}
PRIVATE = {"JenaValve":"JenaValve Technology","Kardium":"Kardium","Field Medical":"Field Medical","Conformal":"Conformal Medical","Imperative Care":"Imperative Care","SoniVie":"SoniVie","Kailera":"Kailera Therapeutics","Verdiva":"Verdiva Bio"}
UNVERIFIED = {"TIL":None,"TLX":"Telix Pharmaceuticals","LB Pharma":"LB Pharmaceuticals","Kelun-Biotech":"Kelun-Biotech","Duality Bio":"Duality Biologics","Dizal":"Dizal"}
FOREIGN = {"Roche":"Hoffmann-La Roche","Akeso":"Akeso","Daiichi":"Daiichi Sankyo","Eisai":"Eisai","Siemens Healthineers":"Siemens Healthineers","CSL":"CSL Behring","Galderma":"Galderma","UCB":"UCB","OTSKY":"Otsuka","Recor":"Recor Medical","MiniMed":"MiniMed"}
# Legacy or subsidiary sponsor names seen on ClinicalTrials.gov for programs the doc ties to a buyer.
ALIASES = {"SYK":["Inari Medical"],"JNJ":["Shockwave Medical","Abiomed","Janssen"],"NVS":["Avidity Biosciences"],"NVO":["Akero Therapeutics"],
 "Roche":["89bio","Genentech"],"PFE":["Metsera"],"LLY":["Centessa Pharmaceuticals"],"BIIB":["Apellis Pharmaceuticals"],"GILD":["Kite"],
 "MDT":["Affera"],"BSX":["Penumbra"],"OTSKY":["Recor Medical"],"ABBV":["Allergan","ImmunoGen"],"BMY":["Karuna Therapeutics"]}
NOTES = {"PEN":"Being acquired by BSX (announced 2026-01-15); fold into BSX once delisted.","ONCR":"Wound down; kept as inactive.",
 "TIL":"Ticker flagged unverified in the Coverage Map; company name unknown.","Recor":"Otsuka subsidiary; tracked by sponsor name."}
def toks(cell):
    out=[]
    for t in cell.split(" · "):
        t=re.sub(r"\s*\(.*?\)","",t).strip()
        for p in t.split("/"):
            if p.strip(): out.append(p.strip())
    return out
co={}
for arena, rows in ARENAS.items():
    for area, large, smid in rows:
        for tier, cell in (("large",large),("smid",smid)):
            for t in toks(cell):
                e=co.setdefault(t,{"ticker":t,"arenas":[],"sub_areas":[],"tier":set()})
                if arena not in e["arenas"]: e["arenas"].append(arena)
                if area not in e["sub_areas"]: e["sub_areas"].append(area)
                e["tier"].add(tier)
for t in COVERAGE: assert t in co, t
out=[]
for t,e in sorted(co.items(), key=lambda kv: kv[0].lower()):
    tier = "private" if t in PRIVATE else ("large" if "large" in e["tier"] else "smid")
    status="sec"
    name=None
    if t in PRIVATE: status, name = "private", PRIVATE[t]
    elif t in UNVERIFIED: status, name = "unverified", UNVERIFIED[t]
    elif t in FOREIGN: status, name = "no_sec", FOREIGN[t]
    elif t=="PEN": status="pending_deal"
    elif t=="ONCR": status="inactive"
    d={"ticker":t}
    if name: d["name"]=name
    d.update({"tier":tier,"status":status,"group":"coverage_map","prior_coverage":t in COVERAGE,"arenas":e["arenas"],"sub_areas":e["sub_areas"]})
    if t in ALIASES: d["sponsor_aliases"]=ALIASES[t]
    if t in NOTES: d["note"]=NOTES[t]
    out.append(d)
for t in ["NBXT","GNLX","RLMD"]:
    out.append({"ticker":t,"tier":"smid","status":"sec","group":"original_spec","prior_coverage":False,"arenas":[],"sub_areas":[]})
hdr = ("# Watchlist built from Jen's Healthcare Equities Coverage Map (2026-12-03) plus the original-spec names.\n"
"# status: sec = resolve CIK and read 8-K/6-K; no_sec = foreign, trials and FDA only; unverified = ticker to be checked;\n"
"# private = trials only; pending_deal / inactive = see note. tier drives trial scope (see config.yaml).\n")
open("watchlist.yaml","w").write(hdr+yaml.safe_dump({"companies":out},sort_keys=False,allow_unicode=True,width=120))
print(len(out), sum(1 for d in out if d["tier"]=="large"), {s:sum(1 for d in out if d["status"]==s) for s in set(d["status"] for d in out)})
