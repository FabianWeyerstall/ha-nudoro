"""The Nudoro panel in the sidebar (admins only)."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration

from .const import DOMAIN

PANEL_URL_PATH: Final = DOMAIN
STATIC_URL: Final = f"/{DOMAIN}_static"
FRONTEND_DIR: Final = Path(__file__).parent / "frontend"
_STATIC_REGISTERED: Final = f"{DOMAIN}_static_registered"


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve the panel's script and add the panel to the sidebar."""
    if "frontend" not in hass.config.components or hass.http is None:
        # No frontend (for example in tests): nothing to show a panel in.
        return
    if not hass.data.get(_STATIC_REGISTERED):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=False)]
        )
        hass.data[_STATIC_REGISTERED] = True
    integration = await async_get_integration(hass, DOMAIN)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name="nudoro-panel",
        sidebar_title="Nudoro",
        sidebar_icon="mdi:bell-ring-outline",
        module_url=f"{STATIC_URL}/nudoro-panel.js?v={integration.version}",
        require_admin=True,
        config={},
    )


@callback
def async_unregister_panel(hass: HomeAssistant) -> None:
    """Remove the panel from the sidebar."""
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
