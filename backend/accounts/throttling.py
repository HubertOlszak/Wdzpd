from rest_framework.throttling import ScopedRateThrottle


class AddressThrottle(ScopedRateThrottle):
    """Limit według adresu klienta, zalogowanego czy nie.

    Domyślny dla widoków z `throttle_scope`: tam, gdzie podaje się dane dowolnego konta, nie ma
    znaczenia, kto wysyła żądanie. Widoki zmieniające tylko własne konto używają
    `ScopedRateThrottle`, który zalogowanych liczy według konta, więc nie zabierają prób
    logowania innym osobom z tej samej sieci.
    """

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
