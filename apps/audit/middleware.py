"""
Stores the current request in thread-local so log_action() can
access it without being explicitly passed the request object.
"""

import threading

_request_local = threading.local()


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _request_local.request = request
        try:
            response = self.get_response(request)
        finally:
            # Always clean up — avoids leaking between requests on the same thread
            _request_local.request = None
        return response
