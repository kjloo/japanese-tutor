from app.gateway.anki.anki_connect_gateway import AnkiConnectGateway
from app.gateway.anki.anki_gateway import AnkiGateway
from app.module.config_module import config

anki_gateway: AnkiGateway = AnkiConnectGateway(config.ANKI_SERVER_URL)
