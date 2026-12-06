import unittest
from plantao_rj.coletar import SULFLU, filtrar_cidades, filtrar_evento, validar_recorte
from plantao_rj.renderizar import roteiro, consolidar, blocos_apresentacao, roteiro_painel, extras_oficiais
from datetime import datetime

class Recorte(unittest.TestCase):
    def test_exclusao(self):
        self.assertEqual(filtrar_cidades(["VOLTA REDONDA","Barra do Pirai","Parati","Paraty","Angra dos Reis","Rio de Janeiro","Niterói","Cabo Frio","NITEROI"]),["Rio de Janeiro","Niterói","Cabo Frio"])
        self.assertEqual(len(SULFLU),15)
    def test_aviso_exclusivo_sul(self):
        self.assertIsNone(filtrar_evento({"local":"Resende","cidades":["Resende","Itatiaia"]}))
    def test_aviso_misto(self):
        e={"local":"Angra dos Reis","cidades":["Angra dos Reis","Rio de Janeiro","Volta Redonda","Niterói"]}
        self.assertEqual(filtrar_evento(e)["cidades"],["Rio de Janeiro","Niterói"])
        with self.assertRaises(ValueError): validar_recorte(e)
    def test_roteiro(self):
        e={"local":"Niterói","cidades":["Niterói","Cabo Frio"],"fonte":"INMET","evento":"Chuvas Intensas","tipo":"chuva","severidade":"Moderate","url":"https://avisos.inmet.gov.br/1","inicio":"2026-11-29T09:00:00-03:00","fim":"2026-11-30T09:00:00-03:00","descricao":"Chuva entre 20 e 30 mm/h ou até 50 mm/dia em Resende.","instrucoes":"Atenção, Volta Redonda."}
        b, a, l, _, _=roteiro({},e)
        texto=str([b,a,l])
        self.assertIn("Niterói",texto)
        self.assertIn("Cabo Frio",texto)
        self.assertNotIn("Resende",texto)
        self.assertNotIn("Volta Redonda",texto)

    def test_consolidacao(self):
        base={"fonte":"Defesa Civil","evento":"Chuvas Intensas","tipo":"chuva","severidade":"Moderate","url":"https://idap.mdr.gov.br/","inicio":"2026-11-29T09:00:00-03:00","fim":"2026-11-30T09:00:00-03:00"}
        a=dict(base,local="Duque de Caxias",cidades=["Duque de Caxias"],aviso_id="a")
        b=dict(base,local="Cabo Frio",cidades=["Cabo Frio","Duque de Caxias"],aviso_id="b",fonte="INMET")
        e=consolidar([a,b],datetime.fromisoformat("2026-11-29T23:00:00-03:00"))
        self.assertEqual(e["cidades"],["Cabo Frio","Duque de Caxias"])
        self.assertEqual(len(e["avisos"]),2)
        x,y,l,_,_=roteiro({},e)
        self.assertIn("Cabo Frio",str([x,y,l]))
        self.assertIn("Duque de Caxias",str([x,y,l]))
        self.assertNotIn("2 municípios",str([x,y,l]))
        self.assertNotIn("por cento",str([x,y]))
        self.assertNotIn("%",l)

    def test_grupo_pequeno_com_total_grande(self):
        base={"fonte":"Defesa Civil","evento":"Chuvas Intensas","tipo":"chuva","severidade":"Moderate","url":"https://idap.mdr.gov.br/","inicio":"2026-11-29T09:00:00-03:00","fim":"2026-11-30T09:00:00-03:00"}
        nomes=["Rio de Janeiro","Niterói","Duque de Caxias","Nova Iguaçu","São Gonçalo","Belford Roxo","São João de Meriti","Nilópolis","Itaboraí","Maricá","Cabo Frio"]
        a=dict(base,local=nomes[0],cidades=nomes,aviso_id="a")
        b=dict(base,local="Niterói",cidades=["Niterói","Cabo Frio"],aviso_id="b",evento="Inundações",tipo="inundacao",severidade="Extreme")
        e=consolidar([a,b],datetime.fromisoformat("2026-11-29T23:00:00-03:00"))
        x,y,l,_,_=roteiro({},e)
        falas=[q["fala"] for q in x+y]
        inundacoes=[q for q in falas if "inundações" in q.lower()]
        self.assertTrue(any("nível vermelho" in q.lower() for q in inundacoes))
        self.assertTrue(any("Niterói" in q and "Cabo Frio" in q for q in inundacoes))
        self.assertTrue(all("por cento" not in q and "2 municípios" not in q for q in inundacoes))
        self.assertEqual(set(e["cidades"]), {"Niterói", "Cabo Frio"})
        self.assertEqual({aviso["severidade"] for aviso in e["avisos"]}, {"Extreme"})
        self.assertFalse(any("chuvas intensas" in q.lower() or "nível amarelo" in q.lower() for q in falas))
        # A saudação ao estado não identifica um município sob alerta.
        texto=" ".join(falas).replace("Atenção, Rio de Janeiro! ", "", 1)
        self.assertTrue(all(n not in texto for n in nomes if n not in e["cidades"]))
        cidades_cards={n for q in x+y if q["dados"].get("grau_alerta") for n in q["dados"]["detalhe"].split(" · ")}
        self.assertEqual(cidades_cards, set(e["cidades"]))
        self.assertNotIn("%", str([x,y,l]))
        self.assertNotIn("por cento",str([x,y,l]).lower())
        self.assertNotIn("recorte",str([x,y,l]).lower())
        ordenadas=[q["fala"] for _,bloco in blocos_apresentacao(x,y) for q in bloco]
        self.assertIn("nível vermelho",ordenadas[0].lower())
        self.assertEqual(sum("Fonte:" in q for q in ordenadas),1)
        self.assertEqual(sum("dia 30 do 11" in q for q in ordenadas),1)
        self.assertNotIn("horas"," ".join(ordenadas))
        x,y,l,_,_,comentarios,lista=roteiro_painel({},e)
        self.assertLessEqual(len(l),2200)
        self.assertTrue(all(n in l for n in e["cidades"]))
        self.assertTrue(all(n not in l for n in nomes if n not in e["cidades"]))
        self.assertIn("Inundações",lista)
        self.assertNotIn("Chuvas Intensas",lista)
        # Com onze municípios na maior gravidade, narrar exatamente dez prioritários.
        grande=consolidar([a],datetime.fromisoformat("2026-11-29T23:00:00-03:00"))
        gx,gy,gl,_,_=roteiro({},grande)
        narracao=" ".join(q["fala"] for q in gx+gy).replace("Atenção, Rio de Janeiro! ", "", 1)
        cidades_cards={n for q in gx+gy if q["dados"].get("grau_alerta") for n in q["dados"]["detalhe"].split(" · ")}
        self.assertEqual(len(cidades_cards),10)
        self.assertTrue(cidades_cards <= set(nomes))
        self.assertEqual(sum(n in narracao for n in nomes),10)
        self.assertIn("Rio de Janeiro",narracao)
        self.assertIn("Niterói",narracao)
        self.assertTrue(all(n in gl for n in nomes))
        self.assertTrue(any("descrição" in q["fala"] for q in x+y))
        self.assertTrue(any(q["dados"].get("fonte_painel") for q in x+y))
        self.assertEqual(extras_oficiais([dict(base,descricao="Chuva entre 30 e 60 mm/h e ventos de 60 a 100 km/h")]),[("CHUVA","entre 30 e 60 mm/h"),("VENTOS","de 60 a 100 km/h")])
        self.assertEqual(extras_oficiais([dict(base,descricao="Chuva até 50 mm/dia"),base]),[])

if __name__=="__main__": unittest.main()
