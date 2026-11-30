import unittest
from plantao_rj.coletar import SULFLU, filtrar_cidades, filtrar_evento, validar_recorte
from plantao_rj.renderizar import roteiro, consolidar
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
        self.assertIn("2 de 78",str(x))

if __name__=="__main__": unittest.main()
