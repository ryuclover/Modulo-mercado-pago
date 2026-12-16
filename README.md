# Módulo de Pagamentos PIX — Mercado Pago (split por médico)

Serviço Flask separado que gera cobranças Pix **direto na conta do médico**, retendo uma
porcentagem para a plataforma. Quem chama é o backend (clinics/totem) com uma API key.

```
paciente paga o Pix ──► conta do médico (Mercado Pago)
                         └─ application_fee ──► conta da plataforma
```

O dinheiro nunca passa pela nossa conta: o Mercado Pago divide no momento do pagamento
(modelo marketplace, `application_fee`). A tarifa do próprio Mercado Pago sobre o Pix é
descontada do médico.

## Como funciona

1. **Cadastro do médico** (equipe Timesaver, via clinics): `POST /payments/pix/sellers` devolve um
   `authorization_url`. O médico abre o link, entra no Mercado Pago e autoriza o app. O Mercado
   Pago redireciona para `/payments/pix/sellers/oauth/callback`, e o módulo guarda os tokens
   **cifrados** e renova sozinho antes de vencerem.
2. **Cobrança**: `POST /payments/pix/` com `seller_id` devolve o Pix copia-e-cola (`copy_paste_code`).
   O totem gera o QR a partir dele.
3. **Pagamento**: o Mercado Pago chama `/payments/pix/webhook`. O módulo valida a assinatura,
   consulta o status na API do Mercado Pago (o corpo da notificação não é confiável) e atualiza.
   O totem consulta `GET /payments/pix/{id}` e segue o fluxo quando vier `approved`.

## Configuração

```bash
pip install -r requirements.txt
cp .env.example .env   # preencha; cada variável está comentada
```

| Variável | Obrigatória | Para quê |
|---|---|---|
| `MERCADO_PAGO_WEBHOOK_SECRET` | sim | validar `x-signature` |
| `MERCADO_PAGO_CLIENT_ID` / `_CLIENT_SECRET` / `_REDIRECT_URI` | para conectar médicos | OAuth |
| `MERCADO_PAGO_NOTIFICATION_URL` | recomendada | onde o MP avisa os pagamentos |
| `MERCADO_PAGO_ACCESS_TOKEN` | só em testes | cobrar na conta da plataforma (sem `seller_id`, **sem taxa**) |
| `PIX_API_KEY` | sim | header `X-API-Key` das rotas |
| `PIX_ENCRYPTION_KEY` | sim | cifra dos tokens dos médicos |
| `PIX_DEFAULT_FEE_PERCENT` | não (3.0) | taxa padrão da plataforma, em % |
| `PIX_TIMEOUT_MINUTES` | não (30) | validade do QR |
| `PIX_DEFAULT_PAYER_EMAIL` | não | e-mail quando o paciente não tem |

```python
from flask import Flask
from payments.mercadopago_pix import PixPaymentModule

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///payments.db"
pix = PixPaymentModule(app)
```

> As tabelas são criadas com `db.create_all()`; não há migração. Em um banco já existente da
> versão anterior, `pix_payments` precisa das colunas novas (`seller_id`, `fee_percent`,
> `fee_amount`, `expires_at`) e de `copy_paste_code` como TEXT.

## API

Todas as rotas exigem `X-API-Key`, **exceto** `/webhook` (assinatura do Mercado Pago) e
`/sellers/oauth/callback` (aberta no navegador do médico, protegida por `state` de uso único).

### Médicos

| Método | Rota | |
|---|---|---|
| POST | `/payments/pix/sellers` | `{"name": "...", "external_id": "123", "fee_percent": 4.5}` (external_id e fee opcionais; `external_id` é o id do médico no sistema chamador e é único, repetido dá `409 SELLER_ALREADY_EXISTS`). Devolve `authorization_url` |
| GET | `/payments/pix/sellers` · `/sellers/{id}` | lista / detalhe (`connected`, `effective_fee_percent`; nunca expõe tokens). `?external_id=123` filtra por médico |
| PATCH | `/payments/pix/sellers/{id}` | `name`, `active`, `fee_percent` (`null` volta ao padrão) |
| POST | `/payments/pix/sellers/{id}/authorize` | novo link para reconectar a conta |

### Cobranças

`POST /payments/pix/`

```json
{
  "amount": 250.00,
  "description": "Consulta - Dra. Fulana",
  "payer_cpf": "529.982.247-25",
  "payer_email": "paciente@email.com",
  "payer_name": "Maria",
  "seller_external_id": "123",
  "external_reference": "ATENDIMENTO-123"
}
```

Só `amount`, `description` e `payer_cpf` são obrigatórios. O médico pode ser indicado por `seller_external_id` (o id dele no sistema chamador) ou por `seller_id` (uuid do serviço). Resposta (`201`):
`id`, `payment_id`, `status` (`pending`), `copy_paste_code`/`qr_code` (Pix copia-e-cola),
`qr_code_url`, `fee_percent`, `fee_amount`, `expires_at`.

- **Repetir a chamada com a mesma `external_reference`** (mesmo valor e médico, ainda aberta)
  devolve a mesma cobrança, sem cobrar duas vezes. Use a referência do atendimento.
- `GET /payments/pix/?external_reference=XYZ` recupera a cobrança pela referência (útil se o chamador perder o id).
- Também: `GET /payments/pix/`, `GET /payments/pix/{id}`, `POST /payments/pix/{id}/sync`.
- Status: `pending`, `approved`, `cancelled` (inclui Pix expirado), `rejected`, `refunded`, ...
  Um status nunca regride (ex.: notificação atrasada de `pending` depois de `approved`).

## Testes

```bash
python -m pytest tests -q          # ou: python -m unittest tests.test_module
```

O HTTP do Mercado Pago é simulado. **Ainda não foi validado contra o Mercado Pago real**
(ver pendências abaixo). `example_app.py` e `run_debug_tests.py` servem para testar manualmente.

## Pendências antes de produção

- Rodar no sandbox/conta real: OAuth de um médico, cobrança com `application_fee`, formato de
  `date_of_expiration`, e confirmar que o `x-signature` de pagamentos feitos com token de
  médico é assinado com o segredo do nosso app.
- Estorno/cancelamento (ex.: médico faltou) ainda não tem rota.
- O refresh token do Mercado Pago é de uso único; com vários workers renovando ao mesmo tempo
  (raro: só nos 7 dias finais de cada 180) um deles pode falhar e o médico reconectar.
- Rate limit na rota de cobrança, se ficar exposta além do backend.
