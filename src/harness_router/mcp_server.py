"""Servidor MCP propio con cálculos eléctricos deterministas."""

import math

from mcp.server import MCPServer

mcp = MCPServer("electrical-tools")


@mcp.tool()
def three_phase_current(
    power_kw: float, voltage_v: float, power_factor: float
) -> str:
    """Corriente de línea de una carga trifásica equilibrada.

    Args:
        power_kw: potencia activa en kW.
        voltage_v: tensión de línea (entre fases) en V.
        power_factor: factor de potencia, mayor que 0 y hasta 1.
    """
    if power_kw <= 0 or voltage_v <= 0:
        raise ValueError("La potencia y la tensión deben ser positivas")
    if not 0 < power_factor <= 1:
        raise ValueError("El factor de potencia debe estar entre 0 y 1")
    current = power_kw * 1000 / (math.sqrt(3) * voltage_v * power_factor)
    return f"{current:.2f} A"


if __name__ == "__main__":
    mcp.run()  # usa stdio: se comunica por entrada y salida estándar
