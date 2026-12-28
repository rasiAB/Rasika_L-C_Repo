from cargomatch.models.user import ADMIN, Session
from cargomatch.web.fields import Fields
from cargomatch.web.routes import Route, done, routes_for
from cargomatch.web.views import pending_document_view, pending_licence_view


class AdminRoutes:
    def __init__(self, app) -> None:
        self._app = app

    def routes(self) -> dict[str, Route]:
        return routes_for(
            ADMIN,
            {
                "pending": self._pending,
                "verify-document": self._verify_document,
                "reject-document": self._reject_document,
                "verify-licence": self._verify_licence,
                "reject-licence": self._reject_licence,
                "expiry-alerts": self._expiry_alerts,
            },
        )

    def _pending(self, session: Session, fields: Fields) -> dict:
        verification = self._app.verification
        return {
            "documents": [
                pending_document_view(document)
                for document in verification.pending_vehicle_documents()
            ],
            "licences": [
                pending_licence_view(licence)
                for licence in verification.pending_licences()
            ],
        }

    def _verify_document(self, session: Session, fields: Fields) -> dict:
        document = self._app.verification.verify_vehicle_document(fields.number("document_id"))
        return done(f"Vehicle document {document.document_number} is {document.status}")

    def _reject_document(self, session: Session, fields: Fields) -> dict:
        document = self._app.verification.reject_vehicle_document(fields.number("document_id"))
        return done(f"Vehicle document {document.document_number} is {document.status}")

    def _verify_licence(self, session: Session, fields: Fields) -> dict:
        licence = self._app.verification.verify_licence(fields.number("licence_id"))
        return done(f"Driver licence {licence.licence_number} is {licence.status}")

    def _reject_licence(self, session: Session, fields: Fields) -> dict:
        licence = self._app.verification.reject_licence(fields.number("licence_id"))
        return done(f"Driver licence {licence.licence_number} is {licence.status}")

    def _expiry_alerts(self, session: Session, fields: Fields) -> dict:
        sent = self._app.expiry.send_alerts()
        return done(
            f"Sent {len(sent)} expiry alerts",
            alerts=[alert.message for alert in sent],
        )
