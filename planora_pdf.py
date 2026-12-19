"""Vector PDF generation from the server's selected plan snapshot."""
from io import BytesIO
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.graphics.shapes import Drawing, Rect, Path, String, Circle, Group
from xml.sax.saxutils import escape
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely.geometry import shape, box, Point
from shapely.ops import polylabel

GREEN=colors.HexColor('#285b46')
NOTE="Proposition d’aménagement — Document non technique, non destiné à l’exécution de travaux."
DISCLAIMER="Les plans sont des propositions d’aménagement et de conception préliminaire, fournies à titre indicatif. Ils ne constituent ni des plans techniques, ni des plans d’exécution, ni des documents destinés à une demande de permis de construire. Les dimensions, surfaces et implantations sont estimatives. Toute construction nécessite une vérification, une adaptation et une validation par un professionnel qualifié, conformément aux réglementations applicables."
PALETTE={'inner':'#f0eee7','bedroom':'#b8d5ef','bathroom':'#bce3de','living':'#f5dba3','kitchen':'#e5bda2','balcony':'#d7e5c7','wall':'#38434a','door':'#ffffff','window':'#69b8d9','front_door':'#ffffff'}
def polygons(g):
 t=g.get('type')
 if t=='Polygon':yield g['coordinates']
 elif t=='MultiPolygon':yield from g['coordinates']
 elif t=='GeometryCollection':
  for child in g['geometries']:yield from polygons(child)
def drawing(p,w,h):
 d=Drawing(490,350)
 s=min(450/(w+2),310/(h+2)); x=(490-w*s)/2;y=(350-h*s)/2
 def X(a):return x+a*s
 def Y(a):return y+a*s
 d.add(Rect(x,y,w*s,h*s,fillColor=colors.HexColor('#e1edd9'),strokeColor=GREEN))
 for k,c in PALETTE.items():
  for poly in polygons(p['layers'].get(k,{})):
   path=Path(fillColor=colors.HexColor(c),strokeColor=colors.HexColor('#68766c'),strokeWidth=.3)
   for ring in poly:
    if not ring:continue
    path.moveTo(X(ring[0][0]),Y(ring[0][1]))
    for a,b in ring[1:]:path.lineTo(X(a),Y(b))
    path.closePath()
   d.add(path)
 for r in p.get('parking',[]):
  d.add(Rect(X(r['x']),Y(h-r['y']-r['h']),r['w']*s,r['h']*s,fillColor=colors.HexColor('#b7bec2'),strokeColor=colors.grey))
  d.add(String(X(r['x']+r['w']/2),Y(h-r['y']-r['h']/2),'Parking',fontSize=6,textAnchor='middle'))
 occupied=[]
 for idx,r in enumerate(p.get('labels',[]),1):
  name=r['name'].replace('Balcon','Terrasse')
  key=next((k for k,n in [('bedroom','Chambre'),('bathroom','Salle d’eau'),('living','Salon'),('kitchen','Cuisine'),('balcony','Terrasse')] if name.startswith(n)),None)
  if not key:continue
  pt=Point(r['x'],r['y'])
  geoms=[shape({'type':'Polygon','coordinates':poly}) for poly in polygons(p['layers'].get(key,{}))]
  room=next((g for g in geoms if g.covers(pt)),None)
  if room is None:continue
  try: center=polylabel(room,tolerance=.03)
  except Exception:center=room.representative_point()
  candidates=[center,pt]
  a,b,c,e=room.bounds
  candidates.extend(Point(a+(c-a)*i/12,b+(e-b)*j/12) for i in range(1,12) for j in range(1,12))
  candidates=[v for v in candidates if room.covers(v)]
  candidates.sort(key=lambda v:room.boundary.distance(v),reverse=True)
  placed=False
  short=name.replace('Salle d’eau','SDE').replace('Chambre','Ch.').replace('Terrasse','Terr.')
  for lines in ([name,f"{r['w']:.2f} × {r['h']:.2f}",f"{r['area']:.2f} m²"],[name,f"{r['area']:.2f} m²"],[name],[short,f"{r['area']:.2f} m²"],[short],[str(idx)]):
   if placed:break
   for f in (7,6.5,6,5.5,5,4.5,4):
    if placed:break
    width=max(stringWidth(t,'Helvetica',f) for t in lines)
    height=len(lines)*f*1.2
    for v in candidates:
     rect=box(v.x-(width/2+1)/s,v.y-(height/2+1)/s,v.x+(width/2+1)/s,v.y+(height/2+1)/s)
     if not room.covers(rect) or any(rect.intersects(o) for o in occupied):continue
     occupied.append(rect)
     for i,t in enumerate(lines):
      d.add(String(X(v.x),Y(v.y)+(len(lines)/2-.8-i)*f*1.2,t,fontName='Helvetica',fontSize=f,textAnchor='middle'))
     placed=True;break
 bx=p['building_x'];by=h-p['building_y']-p['h']
 d.add(Rect(X(bx),Y(by),p['w']*s,p['h']*s,fillColor=None,strokeColor=colors.royalblue,strokeDashArray=[3,2]))
 d.add(String(X(bx+p['w']/2),Y(by+p['h'])+3,f"{p['w']} m",fontSize=8,fillColor=colors.royalblue,textAnchor='middle'))
 d.add(String(X(w)+6,Y(by+p['h']/2),f"{p['h']} m",fontSize=7,fillColor=colors.royalblue))
 d.add(String(X(w/2),Y(h)+24,f"Terrain : {w:g} × {h:g} m",fontSize=9,textAnchor='middle'))
 if p.get('parking'):
  d.add(String(X(w/2),Y(0)-12,'RUE — accès stationnement',fontSize=8,textAnchor='middle'))
 else:
  d.add(String(X(w/2),Y(0)-12,'RUE — orientation possible',fontSize=7,textAnchor='middle'))
  d.add(String(X(w/2),Y(h)+6,'RUE — orientation possible',fontSize=7,textAnchor='middle'))
 pts=[v for poly in polygons(p['layers'].get('front_door',{})) for ring in poly for v in ring]
 if pts:
  a=(min(v[0] for v in pts)+max(v[0] for v in pts))/2;b=(min(v[1] for v in pts)+max(v[1] for v in pts))/2
  d.add(Circle(X(a),Y(b),3,fillColor=colors.orange,strokeColor=colors.white))
  d.add(String(X(a),Y(b)+5,'ENTRÉE',fontSize=6,textAnchor='middle',fillColor=colors.darkorange))
 return d
def generate_pdf(q,plans):
 if not plans:raise ValueError('Aucune proposition disponible')
 w,h=float(q['w']),float(q['h'])
 buf=BytesIO();styles=getSampleStyleSheet()
 styles['Title'].textColor=GREEN;styles['Heading2'].textColor=GREEN
 def P(t,style='BodyText'):return Paragraph(escape(str(t)),styles[style])
 def table(rows,widths):
  t=Table(rows,colWidths=widths,repeatRows=1)
  t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e2ebdf')),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),4),('LINEBELOW',(0,0),(-1,-1),.3,colors.lightgrey)]))
  return t
 story=[Spacer(1,85),P('Votre future maison','Title'),P('Votre dossier de préconception','Heading2'),P(f'Terrain : {w:g} × {h:g} m · {w*h:g} m²'),P(f'{len(plans)} propositions de maison de plain-pied'),Spacer(1,30),P('Important — Nature des documents fournis','Heading2'),P(DISCLAIMER),PageBreak(),P('Comparez vos propositions','Title')]
 rows=[['Plan','Intérieur','Surface bâtie','Cour et jardin','Adéquation']]
 for i,p in enumerate(plans,1):rows.append([str(i),str(p.get('interior') or '—'),str(p['area']),f"{w*h-p['area']-12.5*len(p.get('parking',[])):.1f}",'Correspondance' if p['exact'] else 'Critères ajustés'])
 story.extend([P('Surfaces estimées en m²'),table(rows,[45,95,100,105,145]),P(NOTE)])
 for i,p in enumerate(plans,1):
  story.extend([PageBreak(),P(f'Plan {i} — Maison de plain-pied','Heading2'),P(f"Surface intérieure : {p.get('interior')} m² · Surface bâtie : {p['area']} m² · Cour et jardin : {w*h-p['area']-12.5*len(p.get('parking',[])):.1f} m²"),P('Correspondance aux critères' if p['exact'] else 'Autre possibilité — critères ajustés'),drawing(p,w,h)])
  rows=[['Pièce','Dimensions (m)','Surface (m²)']]+[[str(i)+'. '+r['name'].replace('Balcon','Terrasse'),f"{r['w']:.2f} × {r['h']:.2f}",f"{r['area']:.2f}"] for i,r in enumerate(p.get('labels',[]),1)]
  story.extend([table(rows,[200,150,140]),P(NOTE),P('Dimensions et surfaces estimées. SDE : salle d’eau. Les numéros éventuels renvoient au tableau des pièces. Orientation et accès à confirmer sur le terrain réel. Validation professionnelle nécessaire avant construction.')])
 story.extend([Spacer(1,12),P('Crédits : plans adaptés à partir de ResPlan (github.com/m-agour/ResPlan), CC BY 4.0 (creativecommons.org/licenses/by/4.0/). Rotation et implantation adaptées.')])
 def footer(c,doc):
  c.setFillColor(GREEN);c.setFont('Helvetica-Bold',10);c.drawString(42,810,'PLANORA');c.setFont('Helvetica',8);c.drawString(42,25,'PLANORA · Proposition de préconception');c.drawRightString(553,25,str(doc.page))
 SimpleDocTemplate(buf,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=48,bottomMargin=40).build(story,onFirstPage=footer,onLaterPages=footer)
 return buf.getvalue()
