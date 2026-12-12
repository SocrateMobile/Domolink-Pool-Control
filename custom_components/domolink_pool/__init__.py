"""DomoLink Pool Control — Contrôle de piscine basé sur vos propres capteurs."""

import logging
from datetime import timedelta
from homeassistant.core import HomeAssistant, callback, ServiceCall
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.components import frontend
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util
import os

try:
    from homeassistant.components.http import StaticPathConfig
except ImportError:
    StaticPathConfig = None  # type: ignore[misc,assignment]

from .const import CONF_SHOW_SIDEBAR_PANEL, DOMAIN, PLATFORMS, NAME, VERSION
from .chemistry import compute_all_chemistry

_LOGGER = logging.getLogger(__name__)

class DomolinkPoolCoordinator(DataUpdateCoordinator):
    """Coordinateur qui aggrège les données des capteurs de la piscine."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=5),
        )
        self.entry = entry

    async def _async_update_data(self):
        """Récupère l'état des capteurs configurés."""
        opts = {**self.entry.data, **self.entry.options}
        ph_ent = self.hass.states.get(opts.get("ph_entity", ""))
        water_ent = self.hass.states.get(opts.get("water_temp_entity", ""))
        orp_ent = self.hass.states.get(opts.get("orp_entity", ""))
        cond_ent = self.hass.states.get(opts.get("conductivity_entity", ""))
        air_ent = self.hass.states.get(opts.get("air_temp_entity", ""))
        uv_ent = self.hass.states.get(opts.get("uv_entity", ""))
        pump_ent_id = opts.get("pump_entity", "")
        rain_ent = self.hass.states.get(opts.get("rain_entity", ""))
        wind_ent = self.hass.states.get(opts.get("wind_entity", ""))
        weather_ent = self.hass.states.get(opts.get("weather_entity", ""))
        battery_ent = self.hass.states.get(opts.get("battery_entity", ""))
        pump_mode_ent_id = opts.get("pump_mode_entity", "")

        def safe_float(state):
            try:
                return float(state.state) if state and state.state not in ("unavailable", "unknown") else None
            except (ValueError, TypeError):
                return None

        ph = safe_float(ph_ent)
        water_temp = safe_float(water_ent)
        orp = safe_float(orp_ent)
        cond = safe_float(cond_ent)
        air_temp = safe_float(air_ent)
        uv = safe_float(uv_ent)
        rain = safe_float(rain_ent)
        wind = safe_float(wind_ent)
        battery = safe_float(battery_ent)

        # Fallback météo si non configurés explicitement
        if weather_ent and weather_ent.state not in ("unavailable", "unknown"):
            w_attrs = weather_ent.attributes or {}
            if air_temp is None and "temperature" in w_attrs:
                try:
                    air_temp = float(w_attrs["temperature"])
                except (ValueError, TypeError):
                    pass
            if wind is None and "wind_speed" in w_attrs:
                try:
                    wind = float(w_attrs["wind_speed"])
                except (ValueError, TypeError):
                    pass
            if rain is None:
                for k in ("precipitation_probability", "humidity"):
                    if k in w_attrs:
                        try:
                            rain = float(w_attrs[k])
                            break
                        except (ValueError, TypeError):
                            pass

        base_data = {
            "ph": ph,
            "temperature": water_temp,
            "redox": orp,
            "conductivity": cond,
            "air_temp": air_temp,
            "uv_index": uv,
            "rain_probability": rain,
            "wind_speed": wind,
            "battery": battery,
            "pump_entity": pump_ent_id,
            "pump_mode_entity": pump_mode_ent_id,
            "weather_entity": opts.get("weather_entity", ""),
            "configured_entities": {
                "ph_entity": opts.get("ph_entity"),
                "water_temp_entity": opts.get("water_temp_entity"),
                "orp_entity": opts.get("orp_entity"),
                "conductivity_entity": opts.get("conductivity_entity"),
                "pump_entity": opts.get("pump_entity"),
                "air_temp_entity": opts.get("air_temp_entity"),
                "uv_entity": opts.get("uv_entity"),
                "rain_entity": opts.get("rain_entity"),
                "wind_entity": opts.get("wind_entity"),
                "weather_entity": opts.get("weather_entity"),
                "battery_entity": opts.get("battery_entity"),
                "pump_mode_entity": opts.get("pump_mode_entity"),
            },
            "last_update": dt_util.now()
        }

        # Calculate chemistry
        try:
            chem = compute_all_chemistry(base_data, opts)
            base_data.update(chem)
        except Exception as e:
            _LOGGER.error(f"DomoLink Pool Control: Erreur lors du calcul de la chimie: {e}")

        return base_data

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configuration de DomoLink Pool Control."""
    hass.data.setdefault(DOMAIN, {})

    coordinator = DomolinkPoolCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # 1. Enregistrer le chemin statique pour le frontend
    frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
    if hasattr(hass.http, "async_register_static_paths") and StaticPathConfig is not None:
        try:
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig("/domolink_pool_panel", frontend_dir, cache_headers=False),
                    StaticPathConfig("/domolink_pool_frontend", frontend_dir, cache_headers=False),
                ]
            )
        except Exception as e:
            _LOGGER.debug("DomoLink Pool Control: Erreur lors de l'enregistrement des static paths async: %s", e)
    elif hasattr(hass.http, "register_static_path"):
        try:
            hass.http.register_static_path(
                "/domolink_pool_panel",
                frontend_dir,
                cache_headers=False,
            )
            hass.http.register_static_path(
                "/domolink_pool_frontend",
                frontend_dir,
                cache_headers=False,
            )
        except Exception as e:
            _LOGGER.debug("DomoLink Pool Control: Erreur lors de l'enregistrement des static paths: %s", e)

    # 2. Enregistrer le panel frontend
    if entry.options.get(CONF_SHOW_SIDEBAR_PANEL, entry.data.get(CONF_SHOW_SIDEBAR_PANEL, True)):
        _async_register_panel(hass)
    else:
        _async_remove_panel(hass)

    # 3. Service de rafraîchissement forcé
    async def async_handle_force_sync(call: ServiceCall) -> None:
        """Force refresh of coordinator data."""
        for entry_data in hass.data.get(DOMAIN, {}).values():
            coord = entry_data.get("coordinator")
            if coord:
                await coord.async_request_refresh()

    if not hass.services.has_service(DOMAIN, "force_cloud_sync"):
        hass.services.async_register(DOMAIN, "force_cloud_sync", async_handle_force_sync)

    # Listeners pour mettre à jour automatiquement dès qu'un capteur change
    @callback
    def _async_state_changed(event):
        hass.async_create_task(coordinator.async_request_refresh())

    opts = {**entry.data, **entry.options}
    entities_to_track = [
        opts.get("ph_entity"),
        opts.get("water_temp_entity"),
        opts.get("orp_entity"),
        opts.get("conductivity_entity"),
        opts.get("pump_entity"),
        opts.get("air_temp_entity"),
        opts.get("uv_entity"),
        opts.get("rain_entity"),
        opts.get("wind_entity"),
        opts.get("weather_entity"),
        opts.get("battery_entity"),
        opts.get("pump_mode_entity"),
    ]
    entities_to_track = [e for e in entities_to_track if e]
    if entities_to_track:
        entry.async_on_unload(
            async_track_state_change_event(hass, entities_to_track, _async_state_changed)
        )

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True

def _async_register_panel(hass: HomeAssistant) -> None:
    """Enregistre le panneau latéral DomoLink Pool Control."""
    panel_url = f"/domolink_pool_panel/domolink_pool-panel.js?v={VERSION}"
    try:
        if hasattr(frontend, "add_extra_js_url"):
            frontend.add_extra_js_url(hass, panel_url)

        frontend.async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title=NAME,
            sidebar_icon="mdi:pool",
            frontend_url_path="domolink_pool",
            config={
                "_panel_custom": {
                    "name": "domolink-pool-panel",
                    "module_url": panel_url,
                }
            },
            require_admin=False,
            update=True,
        )
    except Exception as e:
        _LOGGER.debug("DomoLink Pool Control: Panel frontend déjà enregistré ou erreur: %s", e)


def _async_remove_panel(hass: HomeAssistant) -> None:
    """Retire le panneau latéral DomoLink Pool Control."""
    try:
        frontend.async_remove_panel(hass, "domolink_pool")
    except Exception:
        pass


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Déchargement."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        if not hass.data[DOMAIN]:
            _async_remove_panel(hass)
    return unload_ok

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Rechargement."""
    await hass.config_entries.async_reload(entry.entry_id)
