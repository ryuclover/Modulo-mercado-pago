"""EXEMPLOS DE IMPLEMENTAÇÃO - Melhorias Críticas

Este arquivo contém exemplos de código para implementar as melhorias críticas
identificadas na análise SOLID.
"""

# ============================================================================
# 1. IDEMPOTÊNCIA EM WEBHOOKS
# ============================================================================

print("""
╔════════════════════════════════════════════════════════════════════════════╗
║  EXEMPLO 1: Implementar Idempotência em Webhooks                           ║
╚════════════════════════════════════════════════════════════════════════════╝

ANTES (não-idempotente):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    class WebhookProcessor:
        def process_webhook(self, request_body: bytes, signature: str) -> dict:
            webhook_data = self.provider.validate_webhook(request_body, signature)
            payment_id = webhook_data.get("data", {}).get("id")
            
            if action == "payment.updated":
                status = payment_data.get("status")
                self.service.update_payment_status(payment_id, status)  # ← PROBLEMA: Pode ser chamado 2x!
            
            return {"success": True}

PROBLEMA:
├─ Se webhook for reenviado, status é atualizado 2x (ou mais)
├─ Sem verificação se já foi processado
└─ Pode ficar inconsistente


DEPOIS (idempotente):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    class ProcessedWebhook(db.Model):
        \"\"\"Tabela para rastrear webhooks já processados\"\"\"
        id = db.Column(db.String(128), primary_key=True)  # webhook_id único do Mercado Pago
        processed_at = db.Column(db.DateTime, default=datetime.utcnow)
        payload = db.Column(db.JSON)
        result = db.Column(db.JSON)


    class WebhookProcessor:
        def process_webhook(self, request_body: bytes, signature: str) -> dict:
            webhook_data = self.provider.validate_webhook(request_body, signature)
            webhook_id = webhook_data.get("id")  # ← CHAVE: ID único do webhook
            
            # VERIFICAR SE JÁ FOI PROCESSADO
            existing = ProcessedWebhook.query.filter_by(id=webhook_id).first()
            if existing:
                logger.info(f"Webhook {webhook_id} já foi processado")
                return existing.result  # ← Retornar resultado anterior
            
            try:
                result = self._process_webhook_internal(webhook_data)
                
                # GRAVAR COMO PROCESSADO
                processed = ProcessedWebhook(
                    id=webhook_id,
                    payload=webhook_data,
                    result=result
                )
                db.session.add(processed)
                db.session.commit()
                
                return result
                
            except Exception as e:
                logger.error(f"Erro ao processar webhook {webhook_id}: {e}")
                raise

BENEFÍCIOSNO:
✓ Se webhook for reenviado, retorna mesmo resultado anterior
✓ Sem efeito colateral de processing duplo
✓ Seguro para retries automáticos
✓ Auditável: histórico de webhooks processados

════════════════════════════════════════════════════════════════════════════════
""")

# ============================================================================
# 2. CIRCUIT BREAKER PARA MERCADO PAGO
# ============================================================================

print("""
╔════════════════════════════════════════════════════════════════════════════╗
║  EXEMPLO 2: Implementar Circuit Breaker                                    ║
╚════════════════════════════════════════════════════════════════════════════╝

INSTALAÇÃO:
$ pip install pybreaker

IMPLEMENTAÇÃO:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    from pybreaker import CircuitBreaker
    
    class MercadoPagoProvider(PaymentProvider):
        def __init__(self, credentials: MercadoPagoCredentials):
            self.credentials = credentials
            self.headers = {...}
            self.base_url = credentials.base_url
            
            # CIRCUIT BREAKER: se falhar 5x, abre e nega próximas requisições
            self.breaker = CircuitBreaker(
                fail_max=5,                    # Falhar 5x antes de abrir
                reset_timeout=60,              # Tentar reconectar após 60s
                listeners=[self._on_breaker_change]
            )
        
        def _on_breaker_change(self, breaker, *args, **kwargs):
            \"\"\"Callback quando breaker muda de estado\"\"\"
            logger.warning(f"Circuit breaker status: {breaker.name} -> {breaker.state}")
        
        @self.breaker
        def create_payment(self, ...):
            \"\"\"Requisição é protegida pelo breaker\"\"\"
            response = requests.post(...)
            if response.status_code not in (200, 201):
                raise PaymentProviderException(...)
            return ...
        
        @self.breaker
        def get_payment(self, payment_id: str):
            response = requests.get(...)
            if response.status_code == 404:
                raise PaymentProviderException(...)
            return ...

COMPORTAMENTO:
├─ CLOSED: Requisições normais passam
├─ OPEN: Após 5 falhas, começa a rejeitar (fail fast)
├─ HALF_OPEN: Após 60s, tenta recuperar
└─ Se recuperou, volta ao CLOSED

BENEFÍCIOS:
✓ Evita cascata de falhas
✓ Fail fast em vez de timeout
✓ Recuperação automática
✓ Menos carga no Mercado Pago

════════════════════════════════════════════════════════════════════════════════
""")

# ============================================================================
# 3. VALIDAÇÃO E SANITIZAÇÃO ROBUSTA
# ============================================================================

print("""
╔════════════════════════════════════════════════════════════════════════════╗
║  EXEMPLO 3: Validação e Sanitização Robusta                               ║
╚════════════════════════════════════════════════════════════════════════════╝

INSTALAÇÃO:
$ pip install email-validator

IMPLEMENTAÇÃO:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    import re
    from email_validator import validate_email, EmailNotValidError
    from pydantic import BaseModel, Field, validator, constr
    
    class CreatePixPaymentRequest(BaseModel):
        # Email: validação robusta
        payer_email: str = Field(..., description="Email do pagador")
        
        @validator('payer_email')
        def validate_email_field(cls, v):
            try:
                # Validar e normalizar email
                valid = validate_email(v, check_deliverability=False)
                return valid.email
            except EmailNotValidError as e:
                raise ValueError(f"Email inválido: {str(e)}")
        
        # Description: tamanho e conteúdo
        description: constr(min_length=1, max_length=500) = Field(...)
        
        @validator('description')
        def sanitize_description(cls, v):
            # Remove caracteres perigosos
            return re.sub(r'[<>\"\\\'%;()&+]', '', v).strip()
        
        # Amount: validação numérica
        amount: float = Field(..., gt=0, lt=1000000)
        
        @validator('amount')
        def validate_amount(cls, v):
            # Apenas 2 casas decimais (R$ com centavos)
            if len(str(v).split('.')[-1]) > 2:
                raise ValueError("Amount pode ter no máximo 2 casas decimais")
            return round(v, 2)
        
        # External reference: alfanumérico apenas
        external_reference: constr(
            regex=r'^[A-Z0-9_-]{1,64}$',
            min_length=1,
            max_length=64
        ) = Field(default=None)
        
        metadata: dict = Field(default_factory=dict)
        
        @validator('metadata')
        def limit_metadata(cls, v):
            if len(v) > 10:
                raise ValueError("Metadata pode ter no máximo 10 campos")
            return v


BENEFÍCIOS:
✓ Validação robusta com email_validator
✓ Regex para external_reference
✓ Sanitização de description
✓ Limites de tamanho
✓ Proteção contra XSS/injection
✓ Type hints completos com Pydantic

════════════════════════════════════════════════════════════════════════════════
""")

# ============================================================================
# 4. RATE LIMITING
# ============================================================================

print("""
╔════════════════════════════════════════════════════════════════════════════╗
║  EXEMPLO 4: Implementar Rate Limiting                                      ║
╚════════════════════════════════════════════════════════════════════════════╝

INSTALAÇÃO:
$ pip install Flask-Limiter

IMPLEMENTAÇÃO:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address
    from flask import Flask
    
    app = Flask(__name__)
    limiter = Limiter(
        app=app,
        key_func=get_remote_address,
        default_limits=["200 per day", "50 per hour"]
    )
    
    
    def create_pix_blueprint(service, webhook_processor):
        bp = Blueprint("pix_payments", __name__, url_prefix="/payments/pix")
        
        # Rate limit: máximo 10 requisições por minuto
        @bp.route("/", methods=["POST"])
        @limiter.limit("10 per minute")
        def create_payment():
            data = request.get_json(silent=True)
            # ... resto do código
        
        # Rate limit: máximo 60 requisições por minuto
        @bp.route("/", methods=["GET"])
        @limiter.limit("60 per minute")
        def list_payments():
            # ... resto do código
        
        # Rate limit: máximo 30 requisições por minuto
        @bp.route("/<payment_id>", methods=["GET"])
        @limiter.limit("30 per minute")
        def get_payment(payment_id: str):
            # ... resto do código
        
        # Webhook: sem rate limit (ou muito maior)
        @bp.route("/webhook", methods=["POST"])
        @limiter.limit("100 per minute")  
        def webhook():
            # ... resto do código


COMPORTAMENTO:
├─ Conta requisições por IP
├─ Rejeita com 429 Too Many Requests quando limite é atingido
├─ Header X-RateLimit-Remaining mostra requisições restantes
└─ Configurável por endpoint

BENEFÍCIOS:
✓ Proteção contra DoS
✓ Controla abuso de API
✓ Limita custos com Mercado Pago
✓ Justo para todos clientes

════════════════════════════════════════════════════════════════════════════════
""")

# ============================================================================
# 5. AUDITORIA E LOGGING ESTRUTURADO
# ============================================================================

print("""
╔════════════════════════════════════════════════════════════════════════════╗
║  EXEMPLO 5: Auditoria e Logging Estruturado                               ║
╚════════════════════════════════════════════════════════════════════════════╝

INSTALAÇÃO:
$ pip install python-json-logger

IMPLEMENTAÇÃO:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    import json
    import logging
    from pythonjsonlogger import jsonlogger
    from datetime import datetime
    
    # Configurar JSON logging
    logger = logging.getLogger()
    logHandler = logging.StreamHandler()
    formatter = jsonlogger.JsonFormatter()
    logHandler.setFormatter(formatter)
    logger.addHandler(logHandler)
    logger.setLevel(logging.INFO)
    
    
    class PaymentAuditLog(db.Model):
        \"\"\"Tabela de auditoria para pagamentos\"\"\"
        id = db.Column(db.String(36), primary_key=True)
        payment_id = db.Column(db.String(36), nullable=False, index=True)
        action = db.Column(db.String(50))  # created, updated, refunded, etc
        old_status = db.Column(db.String(50))
        new_status = db.Column(db.String(50))
        changed_by = db.Column(db.String(255))  # user ID ou system
        metadata = db.Column(db.JSON)
        timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    
    class PixPaymentService:
        def create_payment(self, ...):
            try:
                # ... criar pagamento
                
                # LOG ESTRUTURADO
                logger.info(
                    "Payment created",
                    extra={
                        "event": "payment_created",
                        "payment_id": payment.id,
                        "amount": amount,
                        "payer_email": payer_email,
                        "status": "pending",
                        "timestamp": datetime.utcnow().isoformat(),
                        "request_id": context.request_id,  # Para rastreabilidade
                    }
                )
                
                # AUDIT TRAIL
                PaymentAuditLog.create(
                    payment_id=payment.id,
                    action="created",
                    old_status=None,
                    new_status="pending",
                    changed_by="system",
                    metadata={
                        "amount": amount,
                        "description": description,
                    }
                )
                
                return payment
                
            except Exception as e:
                logger.error(
                    "Payment creation failed",
                    extra={
                        "event": "payment_creation_failed",
                        "error": str(e),
                        "amount": amount,
                        "timestamp": datetime.utcnow().isoformat(),
                    }
                )
                raise


LOG OUTPUT (JSON):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    {
        "event": "payment_created",
        "payment_id": "uuid-1234",
        "amount": 99.99,
        "payer_email": "cliente@example.com",
        "status": "pending",
        "timestamp": "2024-06-19T10:30:00Z",
        "request_id": "req-abc123",
        "levelname": "INFO",
        "name": "payments.mercadopago_pix.core.services"
    }

BENEFÍCIOS:
✓ Logs estruturados em JSON (legível por máquina)
✓ Auditoria completa de mudanças
✓ Rastreabilidade com request_id
✓ Conformidade com PCI DSS
✓ Fácil integração com ELK/Splunk

════════════════════════════════════════════════════════════════════════════════

""")

print("""
╔════════════════════════════════════════════════════════════════════════════╗
║                           PRÓXIMOS PASSOS                                  ║
╚════════════════════════════════════════════════════════════════════════════╝

RECOMENDADO IMPLEMENTAR NESTA ORDEM:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1️⃣  Idempotência em Webhooks (CRÍTICO)
    └─ Adicionar tabela ProcessedWebhook
    └─ Verificar antes de processar
    
2️⃣  Rate Limiting (CRÍTICO)
    └─ Instalar Flask-Limiter
    └─ Adicionar @limiter.limit aos endpoints
    
3️⃣  Circuit Breaker (CRÍTICO)
    └─ Instalar pybreaker
    └─ Proteger chamadas HTTP ao Mercado Pago
    
4️⃣  Validação Robusta (IMPORTANTE)
    └─ Melhorar Pydantic validators
    └─ Adicionar email_validator
    
5️⃣  Logging Estruturado (IMPORTANTE)
    └─ Instalar python-json-logger
    └─ Adicionar auditoria


ARQUIVOS QUE PRECISAM SER MODIFICADOS:
└─ payments/mercadopago_pix/core/webhook.py (idempotência)
└─ payments/mercadopago_pix/providers/mercadopago.py (circuit breaker)
└─ payments/mercadopago_pix/flask_integration/routes.py (rate limiting)
└─ payments/mercadopago_pix/schemas/__init__.py (validação)
└─ payments/mercadopago_pix/core/services.py (logging)
└─ payments/mercadopago_pix/models/__init__.py (novas tabelas)

════════════════════════════════════════════════════════════════════════════════
""")
