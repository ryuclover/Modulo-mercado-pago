from typing import Optional


class PaymentException(Exception):
    def __init__(self, message: str, code: Optional[str] = None, status_code: int = 400):
        self.message = message
        self.code = code or "PAYMENT_ERROR"
        self.status_code = status_code
        super().__init__(self.message)


class PaymentProviderException(PaymentException):
    def __init__(self, message: str, code: Optional[str] = None):
        super().__init__(message, code, 502)


class PaymentNotFound(PaymentException):
    def __init__(self, payment_id: str):
        super().__init__(f"Pagamento {payment_id} não encontrado", "PAYMENT_NOT_FOUND", 404)


class SellerNotFound(PaymentException):
    def __init__(self, seller_id: str):
        super().__init__(f"Médico {seller_id} não encontrado", "SELLER_NOT_FOUND", 404)


class SellerAlreadyExists(PaymentException):
    def __init__(self, external_id: str, seller_id: str):
        super().__init__(f"Já existe médico com external_id {external_id}", "SELLER_ALREADY_EXISTS", 409)
        self.seller_id = seller_id


class InvalidPaymentData(PaymentException):
    def __init__(self, message: str):
        super().__init__(message, "INVALID_PAYMENT_DATA", 400)


class WebhookValidationError(PaymentException):
    def __init__(self, message: str):
        super().__init__(message, "WEBHOOK_VALIDATION_ERROR", 401)


class ConfigurationError(PaymentException):
    def __init__(self, message: str):
        super().__init__(message, "CONFIGURATION_ERROR", 500)
