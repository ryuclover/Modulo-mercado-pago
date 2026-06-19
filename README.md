# Módulo de Pagamentos PIX - Mercado Pago

Módulo Flask **100% desacoplado e reutilizável** para integração de pagamentos PIX via Mercado Pago. Segue rigorosamente SOLID e Hexagonal Architecture.

## 🚀 Quick Start

### 1. Instalar
```bash
pip install -r requirements.txt
```

### 2. Configurar
```bash
cp .env.example .env
# Edite .env com suas credenciais do Mercado Pago
```

### 3. Usar em seu app Flask
```python
from flask import Flask
from payments.mercadopago_pix import PixPaymentModule

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///payments.db'

pix = PixPaymentModule(app)  # ✅ Pronto!

# Endpoints disponíveis em:
# POST   /payments/pix/
# GET    /payments/pix/
# GET    /payments/pix/{id}
# POST   /payments/pix/{id}/sync
# POST   /payments/pix/webhook
```

### 4. Testar
```bash
python -m unittest tests.test_module -q    # Testes unitários
python run_debug_tests.py                  # Menu de debug
```

## 📚 API Endpoints

### POST /payments/pix/ - Criar Pagamento
```bash
curl -X POST http://localhost:5000/payments/pix/ \
  -H "Content-Type: application/json" \
  -d '{
    "amount": 150.50,
    "description": "Compra de Produto X",
    "payer_email": "cliente@email.com",
    "external_reference": "PED123456"
  }'
```

**Response (201):**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "payment_id": "123456789",
  "amount": 150.50,
  "status": "pending",
  "qr_code": "00020126580014br.gov.bcb.pix...",
  "copy_paste_code": "00020126580014br.gov.bcb.pix...",
  "created_at": "2026-06-18T10:30:00"
}
```

### GET /payments/pix/ - Listar Pagamentos
```bash
curl http://localhost:5000/payments/pix/?page=1&per_page=20&status=pending
```

### GET /payments/pix/{payment_id} - Obter Detalhes
```bash
curl http://localhost:5000/payments/pix/{payment_id}
```

### POST /payments/pix/{payment_id}/sync - Sincronizar Status
```bash
curl -X POST http://localhost:5000/payments/pix/{payment_id}/sync
```

### POST /payments/pix/webhook - Webhook do Mercado Pago
Header obrigatório: `X-Signature`

## 🏗️ Arquitetura

```
┌─────────────────────────────────┐
│  Routes (Flask Blueprint)       │  ← HTTP handling
└──────────┬──────────────────────┘
           │
┌──────────▼──────────────────────┐
│  Schemas (Pydantic)             │  ← Validação
└──────────┬──────────────────────┘
           │
┌──────────▼──────────────────────┐
│  Services (Lógica de Negócio)   │  ← Business logic
└──────────┬──────────────────────┘
           │
    ┌──────┴──────┐
    │             │
┌───▼──────┐  ┌──▼────────────────┐
│Database  │  │Payment Provider   │  ← Abstração agnóstica
└──────────┘  └───────────────────┘
                     │
              ┌──────▼────────┐
              │Mercado Pago   │
              │API (/v1/...)  │
              └───────────────┘
```

### Padrões Implementados
- **Hexagonal Architecture** (Ports & Adapters)
- **Provider Pattern** - Pronto para Stripe, Asaas, etc.
- **Repository Pattern** - Abstração de dados
- **Service Layer** - Lógica de negócio isolada
- **Dependency Injection** - Sem acoplamento
- **SOLID Principles** - Código limpo e manutenível

## 🔒 Segurança

- ✅ Validação HMAC SHA256 de webhooks
- ✅ Credenciais em variáveis de ambiente (não hardcoded)
- ✅ Validação Pydantic de entrada
- ✅ Type hints para segurança estática
- ✅ Logging auditável

## 📦 Estrutura do Projeto

```
.
├── payments/mercadopago_pix/         # Módulo principal
│   ├── core/                          # Domain layer
│   │   ├── config.py                  # Configurações
│   │   ├── entities.py                # Entidades de domínio
│   │   ├── exceptions.py              # Exceções
│   │   ├── services.py                # Serviço
│   │   ├── webhook.py                 # Processador webhook
│   │   ├── providers/                 # Interfaces
│   │   └── repositories/              # Interfaces
│   ├── flask_integration/             # Adapter Flask
│   │   ├── module.py                  # PixPaymentModule
│   │   ├── routes.py                  # Blueprints HTTP
│   │   ├── repositories.py            # SQLAlchemy adapter
│   │   └── config_loader.py           # Carregador env
│   ├── providers/                     # Implementações
│   │   └── mercadopago.py             # Provider MP
│   ├── models/                        # ORM (SQLAlchemy)
│   ├── schemas/                       # Validação (Pydantic)
│   ├── exceptions/                    # Exceções
│   ├── utils/                         # Utilitários
│   └── webhooks/                      # Webhooks
├── tests/
│   └── test_module.py                 # Teste integrado
├── example_app.py                     # App de exemplo
├── run_debug_tests.py                 # Ferramenta debug/testes
├── requirements.txt                   # Dependências
├── .env.example                       # Template env vars
└── README.md                          # Este arquivo
```

## 🔄 Fluxo de Dados

1. **Criação de Pagamento**
   - POST /payments/pix/ → Routes (validação)
   - → Service (lógica) → Provider (Mercado Pago API)
   - → Repository (persistência SQLAlchemy)
   - → Response com QR Code

2. **Sincronização de Status**
   - POST /payments/pix/{id}/sync
   - → Service (busca no MP) → Repository (atualiza BD)

3. **Webhook**
   - POST /payments/pix/webhook
   - → WebhookProcessor (valida HMAC)
   - → Service (processa evento)
   - → Repository (atualiza BD)

## 💡 Integração em Projetos Existentes

### Monolítico
```python
app = Flask(__name__)
pix = PixPaymentModule(app)
app.run()
```

### Com Factory Pattern
```python
def create_app():
    app = Flask(__name__)
    pix = PixPaymentModule(app)
    return app
```

### Acessar Serviço em Rotas
```python
@app.route('/my-endpoint', methods=['POST'])
def my_endpoint():
    service = pix.get_service()
    payment = service.create_payment(...)
    return jsonify(payment.to_dict())
```

## 🧪 Testes

**Teste Unitário Integrado:**
```bash
python -m unittest tests.test_module -q
```

Cobre:
- Exceções customizadas
- Validação de schemas
- Lógica de serviço
- Fluxo de rota Flask

**Testes de Debug/Produção:**
```bash
python run_debug_tests.py
# Menu com 5 opções: routes, simple, QR, exaustive, final
```

## 📋 Pré-requisitos

- Python 3.8+
- Flask 2.0+
- SQLAlchemy 1.4+
- Conta ativa no Mercado Pago
- Access Token + Webhook Secret

## 🚢 Deploy para Produção

1. **Obter Token Real**
   - Acesse: https://www.mercadopago.com.br/developers/
   - Gere token de **PRODUCAO** (sem "TEST-")

2. **Atualizar .env**
   ```bash
   MERCADO_PAGO_ACCESS_TOKEN=seu_token_prod_aqui
   MERCADO_PAGO_WEBHOOK_SECRET=seu_secret_aqui
   ```

3. **Reiniciar**
   ```bash
   python example_app.py
   ```

**Garantia:** Sem mudanças de código necessárias! O módulo é agnóstico a sandbox/production.

## 📖 Referências

- [Mercado Pago API](https://www.mercadopago.com.br/developers/)
- [Flask Documentation](https://flask.palletsprojects.com/)
- [SQLAlchemy ORM](https://docs.sqlalchemy.org/)
- [Pydantic](https://docs.pydantic.dev/)

---

**Status:** ✅ Pronto para Produção | **Arquitetura:** Hexagonal | **Padrões:** SOLID
