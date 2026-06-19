"""Exemplo de aplicação Flask com módulo PIX."""

import os
import uuid
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis de ambiente PRIMEIRO, antes de qualquer importação que as use
env_path = Path(__file__).parent / '.env'
load_dotenv(env_path)

from flask import Flask, jsonify, render_template_string
from payments.mercadopago_pix import PixPaymentModule

# Cria aplicação
app = Flask(__name__)
app.config['ENV'] = 'production'  # Desabilita modo debug
app.config['DEBUG'] = False

# Configuração do banco de dados
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///pix_payments.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Inicializa módulo PIX
try:
    pix = PixPaymentModule(app)
    print("[OK] Modulo PIX inicializado com sucesso!")
except Exception as e:
    print(f"[ERROR] Erro ao inicializar modulo PIX: {e}")
    exit(1)


# ==================== Rotas de Teste ====================

@app.route('/')
def home():
    """Página inicial com instruções."""
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>API de Pagamentos PIX</title>
        <style>
            body { font-family: Arial; margin: 40px; }
            h1 { color: #333; }
            code { background: #f0f0f0; padding: 2px 5px; }
            .endpoint { margin: 20px 0; padding: 15px; background: #f9f9f9; border-left: 4px solid #007bff; }
            .method { font-weight: bold; color: #28a745; }
        </style>
    </head>
    <body>
        <h1>🎯 API de Pagamentos PIX - Mercado Pago</h1>
        
        <h2>Endpoints Disponíveis</h2>
        
        <div class="endpoint">
            <div class="method">POST</div>
            <code>/payments/pix/</code>
            <p>Criar uma cobrança PIX</p>
        </div>
        
        <div class="endpoint">
            <div class="method">GET</div>
            <code>/payments/pix/</code>
            <p>Listar pagamentos (com paginação e filtros)</p>
        </div>
        
        <div class="endpoint">
            <div class="method">GET</div>
            <code>/payments/pix/{payment_id}</code>
            <p>Obter detalhes de um pagamento</p>
        </div>
        
        <div class="endpoint">
            <div class="method">POST</div>
            <code>/payments/pix/{payment_id}/sync</code>
            <p>Sincronizar status com Mercado Pago</p>
        </div>
        
        <div class="endpoint">
            <div class="method">POST</div>
            <code>/payments/pix/webhook</code>
            <p>Webhook para notificações do Mercado Pago</p>
        </div>
        
        <hr>
        
        <h2>Exemplo de Uso</h2>
        <pre>
curl -X POST http://localhost:5000/payments/pix/ \\
  -H "Content-Type: application/json" \\
  -d '{
    "amount": 150.50,
    "description": "Compra de Produto X",
    "payer_email": "cliente@email.com",
    "external_reference": "PED123456"
  }'
        </pre>
    </body>
    </html>
    """
    return render_template_string(html)


@app.route('/test-create', methods=['GET'])
def test_create():
    """Testa criação de pagamento."""
    try:
        service = pix.get_service()
        
        payment = service.create_payment(
            amount=99.99,
            description="Pagamento de Teste",
            payer_email="teste@example.com",
            external_reference="TEST_001"
        )
        
        return jsonify({
            "success": True,
            "payment": payment.to_dict(),
            "message": "Pagamento criado com sucesso!"
        }), 201
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400


@app.route('/simple-test', methods=['GET'])
def simple_test():
    """Testa o token diretamente como o script test_token_pix.py faz."""
    import requests
    
    token = os.getenv("MERCADO_PAGO_ACCESS_TOKEN")
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    payload = {
        'transaction_amount': 500.0,
        'description': 'Teste PIX R$500',
        'payment_method_id': 'pix',
        'payer': {'email': 'teste@test.com', 'identification': {'type': 'CPF', 'number': '00000000000'}},
        'external_reference': 'TEST_' + uuid.uuid4().hex[:8].upper()
    }
    
    r = requests.post('https://api.mercadopago.com/v1/payments', json=payload, headers=headers, timeout=20)
    
    if r.status_code == 201:
        qr = r.json().get('point_of_interaction', {}).get('transaction_data', {}).get('qr_code')
        return jsonify({"status": "success", "qr_code": qr}), 201
    else:
        return jsonify({"status": "error", "error": r.text}), r.status_code


@app.route('/direct-test', methods=['GET'])
def direct_test():
    """Testa o token diretamente como o script test_token_pix.py faz."""
    import requests
    
    token = os.getenv("MERCADO_PAGO_ACCESS_TOKEN")
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    payload = {
        'transaction_amount': 500.0,
        'description': 'Teste PIX R$500',
        'payment_method_id': 'pix',
        'payer': {'email': 'teste@test.com', 'identification': {'type': 'CPF', 'number': '00000000000'}},
        'external_reference': 'TEST_' + uuid.uuid4().hex[:8].upper()
    }
    
    print(f"DEBUG: Token in direct test: {token[:30]}...")
    
    r = requests.post('https://api.mercadopago.com/v1/payments', json=payload, headers=headers, timeout=20)
    print(f"DEBUG: Status: {r.status_code}")
    
    if r.status_code == 201:
        qr = r.json().get('point_of_interaction', {}).get('transaction_data', {}).get('qr_code')
        return jsonify({"status": "success", "qr_code": qr}), 201
    else:
        return jsonify({"status": "error", "error": r.text}), r.status_code


@app.route('/debug/token', methods=['GET'])
def debug_token():
    """Retorna o token carregado em tempo de execução."""
    try:
        from payments.mercadopago_pix.config import PixPaymentConfig

        return jsonify({
            "success": True,
            "token": PixPaymentConfig.MERCADO_PAGO_ACCESS_TOKEN,
            "webhook_secret": PixPaymentConfig.MERCADO_PAGO_WEBHOOK_SECRET,
            "app_url": PixPaymentConfig.APP_URL,
            "webhook_url": PixPaymentConfig.WEBHOOK_URL,
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/debug/create-pix-500', methods=['GET'])
def debug_create_pix_500():
    """Cria um pagamento PIX de R$500 e retorna o QR Code."""
    try:
        service = pix.get_service()
        payment = service.create_payment(
            amount=500.00,
            description="Pagamento teste - R$500",
            payer_email="cliente_teste@example.com",
            external_reference=f"DEBUG_500_{uuid.uuid4().hex[:8].upper()}",
        )

        return jsonify({
            "success": True,
            "payment_id": payment.id,
            "mercadopago_payment_id": payment.payment_id,
            "amount": payment.amount,
            "status": payment.status,
            "qr_code": payment.qr_code,
            "copy_paste_code": payment.copy_paste_code,
        }), 201

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


@app.route('/debug/pix-form', methods=['GET'])
def debug_pix_form():
    """Mostra uma interface web simples para criar PIX."""
    html = """
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>Teste PIX - Mercado Pago</title>
        <script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
        <style>
            body { font-family: Arial, sans-serif; background: #f4f7fb; color: #333; margin: 0; padding: 0; }
            .container { max-width: 680px; margin: 40px auto; padding: 24px; background: white; border-radius: 16px; box-shadow: 0 12px 36px rgba(0,0,0,0.08); }
            h1 { margin-top: 0; color: #1f3b72; }
            label { display: block; margin: 18px 0 6px; font-weight: 600; }
            input, textarea { width: 100%; padding: 12px 14px; border: 1px solid #ccd4e3; border-radius: 10px; font-size: 15px; }
            button { margin-top: 18px; width: 100%; padding: 14px 18px; background: #2464ff; color: white; border: none; border-radius: 12px; font-size: 16px; cursor: pointer; }
            button:hover { background: #1b50d1; }
            .result { margin-top: 24px; padding: 18px; border-radius: 12px; background: #eef3ff; }
            .result h2 { margin-top: 0; }
            .qr { word-break: break-all; background: #fff; border: 1px solid #d4daf0; padding: 14px; border-radius: 12px; font-size: 12px; }
            .qr-image { text-align: center; margin: 20px 0; padding: 20px; background: #fff; border: 2px solid #d4daf0; border-radius: 12px; }
            .qr-image img, .qr-image canvas { max-width: 100%; height: auto; }
            .footer { margin-top: 24px; font-size: 14px; color: #666; }
            .link { color: #2464ff; text-decoration: none; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Teste PIX - Mercado Pago</h1>
            <p>Digite o valor para gerar um QR Code PIX de teste.</p>

            <label for="amount">Valor (R$)</label>
            <input id="amount" type="number" step="0.01" min="0.01" value="500.00" />

            <label for="description">Descrição</label>
            <input id="description" type="text" value="Pagamento teste PIX" />

            <label for="email">Email do pagador</label>
            <input id="email" type="email" value="cliente_teste@example.com" />

            <button id="submit">Gerar QR Code</button>

            <div id="result" class="result" style="display:none;">
                <h2>Resultado</h2>
                <p><strong>Status:</strong> <span id="status"></span></p>
                <p><strong>ID Mercado Pago:</strong> <span id="mercado_pago_id"></span></p>
                
                <p><strong>QR Code (Imagem):</strong></p>
                <div class="qr-image" id="qr_image_container"></div>
                
                <p><strong>QR Code (Texto):</strong></p>
                <pre id="qr_code" class="qr"></pre>
                
                <p><strong>Cópia e cola:</strong></p>
                <pre id="copy_paste_code" class="qr"></pre>
                
                <p><strong>ID local:</strong> <span id="payment_id"></span></p>
            </div>

            <div id="error" class="result" style="display:none; background: #ffe7e7; border-color: #f5c4c4;">
                <h2>Erro</h2>
                <pre id="error_text" class="qr"></pre>
            </div>

            <div class="footer">
                <a class="link" href="/">← Voltar para a home</a>
            </div>
        </div>

        <script>
            const button = document.getElementById('submit');
            button.addEventListener('click', async () => {
                const amount = parseFloat(document.getElementById('amount').value);
                const description = document.getElementById('description').value;
                const payer_email = document.getElementById('email').value;
                const result = document.getElementById('result');
                const error = document.getElementById('error');
                const statusEl = document.getElementById('status');
                const qrCodeEl = document.getElementById('qr_code');
                const qrImageContainer = document.getElementById('qr_image_container');
                const copyEl = document.getElementById('copy_paste_code');
                const paymentIdEl = document.getElementById('payment_id');
                const mercadoIdEl = document.getElementById('mercado_pago_id');
                const errorText = document.getElementById('error_text');

                result.style.display = 'none';
                error.style.display = 'none';
                statusEl.textContent = '';
                qrCodeEl.textContent = '';
                qrImageContainer.innerHTML = '';
                copyEl.textContent = '';
                paymentIdEl.textContent = '';
                mercadoIdEl.textContent = '';
                errorText.textContent = '';

                try {
                    const response = await fetch('/payments/pix/', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            amount,
                            description,
                            payer_email,
                            external_reference: `WEB_UI_${Date.now()}`
                        })
                    });

                    const data = await response.json();
                    if (!response.ok) {
                        throw new Error(data.error || JSON.stringify(data));
                    }

                    statusEl.textContent = data.status || 'pending';
                    qrCodeEl.textContent = data.qr_code || 'Não retornou qr_code';
                    copyEl.textContent = data.copy_paste_code || 'Não retornou copy_paste_code';
                    paymentIdEl.textContent = data.id || data.payment_id || '';
                    mercadoIdEl.textContent = data.payment_id || '';
                    
                    // Renderiza a imagem do QR Code
                    if (data.qr_code) {
                        qrImageContainer.innerHTML = '';
                        new QRCode(qrImageContainer, {
                            text: data.qr_code,
                            width: 300,
                            height: 300,
                            correctLevel: QRCode.CorrectLevel.H
                        });
                    }
                    
                    result.style.display = 'block';
                } catch (err) {
                    errorText.textContent = err.message;
                    error.style.display = 'block';
                }
            });
        </script>
    </body>
    </html>
    """
    return render_template_string(html)


@app.route('/test-list', methods=['GET'])
def test_list():
    """Testa listagem de pagamentos."""
    try:
        service = pix.get_service()
        payments, total = service.list_payments(page=1, per_page=10)
        
        return jsonify({
            "success": True,
            "total": total,
            "payments": [p.to_dict() for p in payments],
            "message": f"Total de {total} pagamento(s)"
        }), 200
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400


@app.route('/docs')
def docs():
    """Documentação em HTML."""
    with open('payments/mercadopago_pix/README.md', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Converte markdown para HTML simples
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Documentação - API PIX</title>
        <style>
            body {{ font-family: Arial; margin: 40px; line-height: 1.6; }}
            h1, h2, h3 {{ color: #333; }}
            code {{ background: #f0f0f0; padding: 2px 5px; }}
            pre {{ background: #f0f0f0; padding: 10px; overflow-x: auto; }}
            table {{ border-collapse: collapse; width: 100%; }}
            td, th {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
            th {{ background: #007bff; color: white; }}
        </style>
    </head>
    <body>
        <h1>📚 Documentação</h1>
        <p><a href="/">← Voltar</a></p>
        <pre>{content}</pre>
    </body>
    </html>
    """
    return html


# ==================== Error Handlers ====================

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Endpoint não encontrado"}), 404


@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Erro interno do servidor"}), 500


if __name__ == '__main__':
    print("""
    ╔════════════════════════════════════════════════════════════╗
    ║   🎯 API de Pagamentos PIX - Mercado Pago                  ║
    ║   Servidor iniciado em http://localhost:5000               ║
    ║   Acesse / para ver os endpoints disponíveis               ║
    ║   Acesse /docs para documentação completa                  ║
    ╚════════════════════════════════════════════════════════════╝
    """)
    
    app.run(debug=False, port=5000)
