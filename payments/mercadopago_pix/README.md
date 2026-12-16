# mercadopago_pix

Pacote do módulo. A documentação (configuração, API, split por médico) está no
[README da raiz](../../README.md).

```
core/              regras de negócio sem Flask (serviços, médicos/OAuth, webhook, validações)
providers/         Mercado Pago (pagamentos, OAuth, assinatura de webhook)
flask_integration/ rotas, repositórios SQLAlchemy, montagem do módulo
models/ schemas/   tabelas e validação de entrada
```
