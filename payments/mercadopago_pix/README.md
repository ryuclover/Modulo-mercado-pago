# Módulo de Pagamentos PIX - Mercado Pago

Um módulo Flask 100% desacoplado e reutilizável para integração de pagamentos PIX via Mercado Pago. Segue rigorosamente os princípios SOLID e padrões de arquitetura profissional.

## 🎯 Características

- ✅ **Plugin Architecture**: Funciona como um plugin independente em qualquer projeto Flask
- ✅ **Padrão Provider**: Desacoplado de implementações específicas (pronto para Stripe, Asaas, etc.)
- ✅ **Type Hints**: Tipagem completa com mypy
- ✅ **Validação**: Schemas Pydantic para validação robusta de dados
- ✅ **Webhooks Seguros**: Validação HMAC SHA256 de assinatura
- ✅ **Logging Estruturado**: Logs descritivos para auditoria
- ✅ **Tratamento de Erros**: Exceções customizadas e tratamento robusto
- ✅ **Variáveis de Ambiente**: Configuração via env vars
- ✅ **Banco de Dados**: Modelo SQLAlchemy para persistência

## 📋 Pré-requisitos

- Python 3.8+
- Flask 2.0+
- SQLAlchemy 1.4+
- Conta ativa no Mercado Pago
- Access Token e Webhook Secret do Mercado Pago

## 🚀 Instalação

### 1. Instalar Dependências

```bash
pip install -r requirements.txt
```

### 2. Variáveis de Ambiente

Crie um arquivo `.env` na raiz do seu projeto:

```env
# Obrigatórias
MERCADO_PAGO_ACCESS_TOKEN=seu_token_aqui
MERCADO_PAGO_WEBHOOK_SECRET=seu_webhook_secret_aqui

# Opcionais
APP_URL=https://seu-app.com
WEBHOOK_URL=https://seu-app.com/payments/pix/webhook
PIX_DEBUG=False
PIX_LOG_LEVEL=INFO
PIX_MIN_AMOUNT=0.01
PIX_MAX_AMOUNT=999999.99
PIX_TIMEOUT_MINUTES=30
```

### 3. Registrar o Módulo

No seu arquivo principal Flask:

```python
from flask import Flask
from payments.mercadopago_pix import PixPaymentModule

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///payments.db'

# Inicializa o módulo PIX
pix = PixPaymentModule(app)

if __name__ == '__main__':
    app.run(debug=True)
```

## 📚 API Endpoints

### POST /payments/pix/
**Criar Cobrança PIX**

Request:
```json
{
    "amount": 150.50,
    "description": "Compra de Produto X",
    "payer_email": "cliente@email.com",
    "external_reference": "PED123456",
    "metadata": {
        "order_id": "123",
        "customer_id": "456"
    }
}
```

Response (201 Created):
```json
{
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "external_reference": "PED123456",
    "payment_id": "123456789",
    "amount": 150.50,
    "description": "Compra de Produto X",
    "status": "pending",
    "payer_email": "cliente@email.com",
    "qr_code": "00020126580014br.gov.bcb...",
    "copy_paste_code": "00020126580014br.gov.bcb...",
    "qr_code_url": "https://mercado-pago.url/qr",
    "metadata": {"mercado_pago_id": "123456789"},
    "created_at": "2026-06-18T10:30:00",
    "updated_at": "2026-06-18T10:30:00"
}
```

---

### GET /payments/pix/
**Listar Pagamentos com Filtros**

Query Parameters:
- `page`: Número da página (default: 1)
- `per_page`: Itens por página (default: 20, máx: 100)
- `status`: Filtro por status (pending, approved, rejected, etc)
- `email`: Filtro por email do pagador

Example:
```bash
GET /payments/pix/?page=1&per_page=10&status=pending&email=cliente@email.com
```

Response (200 OK):
```json
{
    "items": [
        {
            "id": "550e8400-e29b-41d4-a716-446655440000",
            "external_reference": "PED123456",
            "payment_id": "123456789",
            "amount": 150.50,
            "description": "Compra de Produto X",
            "status": "pending",
            "payer_email": "cliente@email.com",
            "qr_code": "00020126580014br.gov.bcb...",
            "copy_paste_code": "00020126580014br.gov.bcb...",
            "qr_code_url": "https://mercado-pago.url/qr",
            "metadata": null,
            "created_at": "2026-06-18T10:30:00",
            "updated_at": "2026-06-18T10:30:00"
        }
    ],
    "total": 42,
    "page": 1,
    "per_page": 10
}
```

---

### GET /payments/pix/{payment_id}
**Obter Detalhes de um Pagamento**

Path Parameters:
- `payment_id`: ID local do pagamento

Example:
```bash
GET /payments/pix/550e8400-e29b-41d4-a716-446655440000
```

Response (200 OK):
```json
{
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "external_reference": "PED123456",
    "payment_id": "123456789",
    "amount": 150.50,
    "description": "Compra de Produto X",
    "status": "pending",
    "payer_email": "cliente@email.com",
    "qr_code": "00020126580014br.gov.bcb...",
    "copy_paste_code": "00020126580014br.gov.bcb...",
    "qr_code_url": "https://mercado-pago.url/qr",
    "metadata": null,
    "created_at": "2026-06-18T10:30:00",
    "updated_at": "2026-06-18T10:30:00"
}
```

---

### POST /payments/pix/{payment_id}/sync
**Sincronizar Status com Provedor**

Força a sincronização do status com o Mercado Pago (útil para webhook com falha).

Path Parameters:
- `payment_id`: ID local do pagamento

Example:
```bash
POST /payments/pix/550e8400-e29b-41d4-a716-446655440000/sync
```

Response (200 OK):
```json
{
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "external_reference": "PED123456",
    "payment_id": "123456789",
    "amount": 150.50,
    "description": "Compra de Produto X",
    "status": "approved",
    "payer_email": "cliente@email.com",
    "qr_code": "00020126580014br.gov.bcb...",
    "copy_paste_code": "00020126580014br.gov.bcb...",
    "qr_code_url": "https://mercado-pago.url/qr",
    "metadata": null,
    "created_at": "2026-06-18T10:30:00",
    "updated_at": "2026-06-18T10:32:15"
}
```

---

### POST /payments/pix/webhook
**Receber Notificações de Webhook**

Header Obrigatório:
- `X-Signature`: Assinatura HMAC SHA256

O webhook é automaticamente processado e o status do pagamento é atualizado no banco.

Response (200 OK):
```json
{
    "success": true,
    "message": "Pagamento atualizado",
    "payment_id": 123456789
}
```

## 🔌 Usando o Serviço Diretamente

Você também pode acessar o serviço diretamente em suas rotas:

```python
from flask import Flask, jsonify
from payments.mercadopago_pix import PixPaymentModule

app = Flask(__name__)
pix = PixPaymentModule(app)

@app.route('/my-payment')
def my_payment():
    service = pix.get_service()
    
    # Criar pagamento
    payment = service.create_payment(
        amount=100.00,
        description="Meu Pagamento",
        payer_email="cliente@email.com",
        external_reference="MY_REF_123"
    )
    
    return jsonify(payment.to_dict())

@app.route('/check-payment/<payment_id>')
def check_payment(payment_id):
    service = pix.get_service()
    
    # Obter pagamento
    payment = service.get_payment(payment_id)
    
    # Sincronizar com provedor
    synced = service.sync_payment_status(payment_id)
    
    return jsonify(synced.to_dict())
```

## 🏗️ Arquitetura

```
payments/mercadopago_pix/
├── __init__.py              # Classe PixPaymentModule (API pública)
├── config.py                # Configurações e validação
├── models/                  # Modelos SQLAlchemy
│   └── __init__.py         # PixPayment model
├── schemas/                 # Schemas Pydantic
│   └── __init__.py         # Request/Response schemas
├── exceptions/              # Exceções customizadas
│   └── __init__.py
├── providers/               # Padrão Provider (abstração)
│   ├── base.py             # PaymentProvider (interface)
│   ├── mercadopago.py      # Implementação Mercado Pago
│   └── __init__.py
├── services/                # Lógica de negócio
│   └── __init__.py         # PixPaymentService
├── routes/                  # Endpoints Flask
│   └── __init__.py         # Blueprints
├── webhooks/                # Processadores de webhooks
│   ├── processor.py        # WebhookProcessor
│   └── __init__.py
└── utils/                   # Utilitários
    └── __init__.py
```

### Separação de Responsabilidades

- **Models**: Apenas persistência em BD
- **Schemas**: Validação de entrada/saída
- **Services**: Lógica de negócio (sem Flask)
- **Providers**: Interface com provedores externos
- **Routes**: Apenas HTTP (sem lógica)
- **Webhooks**: Processamento de eventos externos
- **Exceptions**: Erros customizados com status codes

## 🔄 Fluxo de Pagamento

```
1. Cliente → POST /payments/pix/
   └─ Service.create_payment()
      └─ Provider.create_payment() [Mercado Pago API]
         └─ Retorna QR Code
      └─ Salva em BD
      └─ Retorna detalhes com QR Code

2. Cliente escaneia QR Code e paga (Mercado Pago)

3. Mercado Pago → POST /payments/pix/webhook
   └─ WebhookProcessor.process_webhook()
      └─ Valida assinatura
      └─ Service.update_payment_status()
      └─ BD atualizado

4. Aplicação pode sincronizar manualmente se necessário
   GET /payments/pix/{id}/sync
   └─ Service.sync_payment_status()
      └─ Provider.get_payment() [Mercado Pago API]
      └─ BD atualizado
```

## 🛡️ Segurança

- ✅ Validação HMAC SHA256 de webhooks
- ✅ Tipagem forte (mypy)
- ✅ Validação de entrada (Pydantic)
- ✅ Tratamento robusto de erros
- ✅ Senhas/tokens via variáveis de ambiente
- ✅ Logging de todas as operações

## 🤝 Extensibilidade

### Adicionar Novo Provedor (ex: Stripe)

1. Crie `providers/stripe.py`:

```python
from .base import PaymentProvider, PaymentResponse

class StripeProvider(PaymentProvider):
    def __init__(self, api_key: str, webhook_secret: str):
        self.api_key = api_key
        self.webhook_secret = webhook_secret
    
    def create_payment(self, ...):
        # Implementação Stripe
        pass
    
    def get_payment(self, ...):
        # Implementação Stripe
        pass
    
    def validate_webhook(self, ...):
        # Implementação Stripe
        pass
```

2. Use na inicialização:

```python
from payments.mercadopago_pix import PixPaymentModule
from payments.mercadopago_pix.providers import StripeProvider

app = Flask(__name__)
provider = StripeProvider(api_key="...", webhook_secret="...")
pix = PixPaymentModule(app)
# Internamente usa o provider fornecido
```

Nenhuma alteração necessária no resto do código!

## 📊 Modelos de Dados

### PixPayment

```python
{
    "id": str,                      # UUID local
    "external_reference": str,      # Seu ID (pedido, transação, etc)
    "payment_id": str,              # ID no Mercado Pago
    "amount": float,                # Valor em reais
    "description": str,             # Descrição da cobrança
    "status": str,                  # pending, approved, rejected, etc
    "payer_email": str,             # Email do pagador
    "qr_code": str,                 # QR Code em string
    "qr_code_url": str,             # URL da imagem QR Code
    "copy_paste_code": str,         # Código PIX (copia e cola)
    "metadata": dict,               # Dados adicionais
    "created_at": datetime,         # Data de criação
    "updated_at": datetime          # Data de última atualização
}
```

## 🔍 Status de Pagamento

| Status | Descrição |
|--------|-----------|
| `pending` | Aguardando pagamento |
| `approved` | Pagamento aprovado ✓ |
| `processing` | Processando |
| `authorized` | Autorizado |
| `disputed` | Em disputa |
| `rejected` | Rejeitado ✗ |
| `cancelled` | Cancelado |
| `refunded` | Reembolsado |
| `chargeback` | Chargeback |

## 🐛 Debug

Habilite modo debug para logs verbosos:

```env
PIX_DEBUG=True
PIX_LOG_LEVEL=DEBUG
```

Os logs serão exibidos no console/arquivo conforme configurado.

## 📝 Tratamento de Erros

Todas as exceções retornam HTTP com código apropriado:

```python
try:
    service.create_payment(...)
except InvalidPaymentData as e:
    # 400 Bad Request
    # {"error": "mensagem", "code": "INVALID_PAYMENT_DATA"}
except PaymentProviderException as e:
    # 502 Bad Gateway
    # {"error": "mensagem", "code": "MERCADO_PAGO_*"}
except PaymentNotFound as e:
    # 404 Not Found
```

## 🧪 Testes

Para testar, use o modo sandbox do Mercado Pago:

1. Crie conta sandbox em https://sandbox.mercadopago.com
2. Gere tokens de teste
3. Configure variáveis com tokens de sandbox
4. Use emails de teste fornecidos pelo Mercado Pago

## 📦 Dependências

```
Flask==2.3.0
Flask-SQLAlchemy==3.0.0
SQLAlchemy==2.0.0
Pydantic==2.0.0
python-dotenv==1.0.0
requests==2.31.0
```

## 📄 Licença

MIT

## 👨‍💻 Autor

Desenvolvido seguindo princípios SOLID e best practices de engenharia de software.

---

**Pronto para integração profissional em produção! 🚀**
