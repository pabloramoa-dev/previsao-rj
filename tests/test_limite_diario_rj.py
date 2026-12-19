import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from plantao_rj import limite_diario as limite
from politica_alertas import filtrar_oficiais, filtrar_modelos


class LimiteDiario(unittest.TestCase):
    agora = datetime.fromisoformat('2026-12-18T14:30:00-03:00')

    def setUp(self):
        self.env = patch.dict(os.environ, {
            'GITHUB_REPOSITORY': 'pabloramoa-dev/previsao-rj',
            'GH_TOKEN': 'teste', 'GITHUB_SHA': 'a' * 40,
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_dia_brasilia_nao_dia_utc(self):
        self.assertEqual(limite.dia_local(datetime.fromisoformat('2026-12-19T01:30:00+00:00')), '2026-12-18')

    @patch.object(limite.requests, 'post')
    @patch.object(limite.requests, 'get')
    def test_publicacao_antes_das_14_bloqueada(self, get, post):
        self.assertFalse(limite.reservar({}, self.agora.replace(hour=13), '123'))
        get.assert_not_called()
        post.assert_not_called()

    @patch.object(limite.requests, 'post')
    def test_recibo_antigo_ou_tentativa_bloqueia_novo_aviso(self, post):
        for recibo in ({'REELS': '99'}, {'REELS_container': '88'}, {'reservado_em': 'hoje'}):
            self.assertFalse(limite.reservar({'2026-12-18:chuva:Niteroi:aviso-a': recibo}, self.agora, '123'))
        post.assert_not_called()

    @patch.object(limite.requests, 'post', return_value=Mock(status_code=201))
    @patch.object(limite.requests, 'get', return_value=Mock(status_code=404))
    def test_reserva_usa_conta_e_dia_e_ignora_cidade(self, get, post):
        self.assertTrue(limite.reservar({'2026-12-17:chuva': {'REELS': '1'}}, self.agora, '123'))
        self.assertEqual(post.call_args.kwargs['json']['ref'], 'refs/tags/alerta-diario-123-2026-12-18')

    @patch.object(limite.requests, 'post')
    @patch.object(limite.requests, 'get', return_value=Mock(status_code=200))
    def test_reexecucao_sem_recibo_local_bloqueada(self, get, post):
        self.assertFalse(limite.reservar({}, self.agora, '123'))
        post.assert_not_called()

    @patch.object(limite.requests, 'post', return_value=Mock(status_code=422))
    @patch.object(limite.requests, 'get', side_effect=[Mock(status_code=404), Mock(status_code=200)])
    def test_duas_execucoes_somente_uma_reserva(self, get, post):
        self.assertFalse(limite.reservar({}, self.agora, '123'))

    @patch.object(limite.requests, 'post')
    @patch.object(limite.requests, 'get', return_value=Mock(status_code=403))
    def test_falha_de_consulta_nao_libera_publicacao(self, get, post):
        with self.assertRaises(RuntimeError):
            limite.reservar({}, self.agora, '123')
        post.assert_not_called()

    @patch.object(limite.requests, 'post', side_effect=limite.requests.Timeout)
    @patch.object(limite.requests, 'get', return_value=Mock(status_code=404))
    def test_reserva_incerta_nao_autoriza_meta(self, get, post):
        with self.assertRaises(limite.requests.Timeout):
            limite.reservar({}, self.agora, '123')
        self.assertEqual(post.call_count, 1)

    @patch.object(limite.requests, 'post', return_value=Mock(status_code=422))
    @patch.object(limite.requests, 'get', return_value=Mock(status_code=404))
    def test_erro_de_validacao_nao_e_tratado_como_reserva(self, get, post):
        with self.assertRaises(RuntimeError):
            limite.reservar({}, self.agora, '123')

    def test_vermelho_e_env_nao_furam_limite(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'ALERTA_LIMITE_DIA': '99'}):
            d = Path(tmp) / 'data'
            d.mkdir()
            (d / 'plantao_rj_publicacoes.json').write_text(json.dumps({'2026-12-18:chuva:a': {'REELS': '1'}}))
            avisos, _ = filtrar_oficiais([{'severidade': 'Extreme'}], self.agora, tmp)
            self.assertEqual(avisos, [])
            self.assertEqual(filtrar_modelos([{'tipo': 'vento'}], self.agora, tmp), [])

    @patch.object(limite, 'datetime')
    def test_nao_publica_se_virou_o_dia(self, clock):
        clock.now.return_value = self.agora.replace(day=19, hour=0)
        with self.assertRaises(RuntimeError):
            limite.conferir_dia('2026-12-18')

    @patch('plantao_rj.limite_diario.reservar', return_value=False)
    @patch('plantao_rj.coletar.validar_recorte')
    @patch('plantao_rj.renderizar.fresh')
    @patch('plantao_rj.publicar.requests.post')
    @patch('plantao_rj.publicar.requests.get')
    def test_publicador_nao_chama_meta_post_quando_bloqueado(self, get, post, fresh, validar, reservar):
        from datetime import timedelta
        from plantao_rj import publicar as pub
        agora = datetime.now(limite.TZ)
        evento = {'cidades': ['Niterói'], 'aviso_id': 'novo', 'avisos': [],
                  'fim': (agora + timedelta(hours=2)).isoformat(), 'tipo': 'chuva'}
        fresh.return_value = evento
        get.return_value = Mock(ok=True, json=lambda: {'id': '123', 'username': 'previsaorj'})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'IG_USER_ID': '123', 'IG_ACCESS_TOKEN': 'teste'}):
            out = Path(tmp)
            (out / 'consulta.json').write_text(json.dumps({'data': agora.date().isoformat(),
                'emitido_em': agora.isoformat(), 'publicar': True, 'eventos': [evento]}))
            (out / 'manifesto.json').write_text(json.dumps(dict(evento, motor='HyperFrames', personagens=['bia', 'bira'])))
            (out / 'LEGENDA.txt').write_text('Resumo de alertas @previsaorj')
            with patch.object(pub, 'BASE_OUT', out), patch.object(pub, 'STATE', out / 'estado.json'):
                pub.publicar('https://github.com/pabloramoa-dev/previsao-rj/releases/download/teste/ALERTA.mp4')
        reservar.assert_called_once()
        post.assert_not_called()

    def test_radar_nao_possui_publicador_ou_secrets(self):
        s = Path('.github/workflows/publicar_radar.yml').read_text()
        self.assertNotIn('IG_ACCESS_TOKEN', s)
        self.assertNotIn('--publicar', s)
        self.assertNotIn('git clone', s)

    def test_agenda_unica_e_sem_gatilho_push(self):
        s = Path('.github/workflows/plantao_independente_rj.yml').read_text()
        self.assertEqual(s.count('cron:'), 1)
        self.assertIn("'0 17 * * *'", s)
        self.assertNotIn('  push:', s)
        self.assertNotIn('PLANTAO_CORRIGIR_SULFLU', s)
        self.assertNotIn('PUBLICAR_APROVADO', s)


if __name__ == '__main__':
    unittest.main()
