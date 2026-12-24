import {
  CategoryScale,
  Chart,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
} from "chart.js";
import { t } from "../messages";

Chart.register(CategoryScale, LinearScale, PointElement, LineElement, LineController, Tooltip);

type RateChartPayload = {
  pair: string;
  baseCurrency: string;
  quoteCurrency: string;
  selectedDate: string;
  labels: string[];
  dates: string[];
  rates: string[];
  selectedIndex: number | null;
};

function parsePayload(canvas: HTMLCanvasElement): RateChartPayload {
  const dataId = canvas.dataset.chartDataId;
  if (!dataId) throw new Error("Historical chart data reference is missing.");

  const script = document.getElementById(dataId);
  if (!(script instanceof HTMLScriptElement) || script.type !== "application/json") {
    throw new Error("Historical chart data payload is missing.");
  }

  const value = JSON.parse(script.textContent ?? "") as Partial<RateChartPayload>;
  if (
    typeof value.pair !== "string" ||
    typeof value.baseCurrency !== "string" ||
    typeof value.quoteCurrency !== "string" ||
    typeof value.selectedDate !== "string" ||
    !Array.isArray(value.labels) ||
    !Array.isArray(value.dates) ||
    !Array.isArray(value.rates) ||
    value.labels.length !== value.rates.length ||
    value.dates.length !== value.rates.length
  ) {
    throw new Error("Historical chart data payload is invalid.");
  }

  const rates = value.rates.map((rate) => Number(rate));
  if (rates.some((rate) => !Number.isFinite(rate) || rate <= 0)) {
    throw new Error("Historical chart contains an invalid rate.");
  }

  return {
    pair: value.pair,
    baseCurrency: value.baseCurrency,
    quoteCurrency: value.quoteCurrency,
    selectedDate: value.selectedDate,
    labels: value.labels.map(String),
    dates: value.dates.map(String),
    rates: value.rates.map(String),
    selectedIndex:
      typeof value.selectedIndex === "number" &&
      Number.isInteger(value.selectedIndex) &&
      value.selectedIndex >= 0 &&
      value.selectedIndex < value.rates.length
        ? value.selectedIndex
        : null,
  };
}

/** A canvas needs a finished colour, and a token may still hold one for each theme. */
function cssColor(element: Element, property: string): string {
  const probe = document.createElement("span");
  probe.hidden = true;
  probe.style.color = `var(${property})`;
  element.append(probe);
  const { color } = getComputedStyle(probe);
  probe.remove();
  return color;
}

function renderRateChart(canvas: HTMLCanvasElement): void {
  if (!canvas.isConnected || canvas.dataset.rateChartEnhanced === "true") return;

  const statusId = canvas.getAttribute("aria-describedby");
  const status = statusId ? document.getElementById(statusId) : null;

  try {
    const payload = parsePayload(canvas);
    const root = canvas.closest(".qa-rate-series") ?? document.body;
    const brand = cssColor(root, "--color-brand");
    const muted = cssColor(root, "--color-muted");
    const border = cssColor(root, "--color-border-subtle");
    const ink = cssColor(root, "--color-ink");
    const rates = payload.rates.map(Number);
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    new Chart(canvas, {
      type: "line",
      data: {
        labels: payload.labels,
        datasets: [
          {
            data: rates,
            borderColor: brand,
            borderWidth: 2,
            backgroundColor: brand,
            fill: false,
            tension: 0,
            spanGaps: false,
            pointRadius: (context) => (context.dataIndex === payload.selectedIndex ? 4 : 0),
            pointHoverRadius: (context) => (context.dataIndex === payload.selectedIndex ? 6 : 4),
            pointBorderWidth: (context) => (context.dataIndex === payload.selectedIndex ? 2 : 0),
            pointBorderColor: ink,
          },
        ],
      },
      options: {
        locale: document.documentElement.lang || undefined,
        responsive: true,
        maintainAspectRatio: false,
        animation: reducedMotion ? false : { duration: 220 },
        normalized: true,
        interaction: {
          intersect: false,
          mode: "index",
        },
        plugins: {
          legend: {
            display: false,
          },
          tooltip: {
            callbacks: {
              title: (items) => items[0]?.label ?? "",
              label: (context) =>
                t("{quote} per {base}: {value}", {
                  quote: payload.quoteCurrency,
                  base: payload.baseCurrency,
                  value: context.formattedValue,
                }),
            },
          },
        },
        scales: {
          x: {
            grid: {
              display: false,
            },
            ticks: {
              autoSkip: true,
              color: muted,
              maxRotation: 0,
              maxTicksLimit: 6,
            },
            border: {
              color: border,
            },
          },
          y: {
            beginAtZero: false,
            grid: {
              color: border,
            },
            ticks: {
              color: muted,
              maxTicksLimit: 5,
            },
            border: {
              display: false,
            },
          },
        },
      },
    });

    canvas.dataset.rateChartEnhanced = "true";
    if (status) {
      status.textContent =
        payload.selectedIndex === null
          ? t(
              "Visual chart ready. The selected exact observation is not represented by this aggregated series; use the table and summary for exact semantics.",
            )
          : t(
              "Visual chart ready. The selected historical observation is marked on the line; the table contains the same series data.",
            );
    }
  } catch {
    canvas.hidden = true;
    if (status) {
      status.textContent = t(
        "Visual chart is unavailable. The historical summary and data table remain available.",
      );
      status.classList.remove("qa-visually-hidden");
    }
  }
}

export function enhanceRateCharts(root: ParentNode = document): void {
  for (const canvas of root.querySelectorAll<HTMLCanvasElement>("[data-rate-chart]")) {
    renderRateChart(canvas);
  }
}

export function destroyRateCharts(root: ParentNode): void {
  const canvases: HTMLCanvasElement[] = [];
  if (root instanceof HTMLCanvasElement && root.matches("[data-rate-chart]")) {
    canvases.push(root);
  }
  canvases.push(...root.querySelectorAll<HTMLCanvasElement>("[data-rate-chart]"));

  for (const canvas of canvases) {
    Chart.getChart(canvas)?.destroy();
    delete canvas.dataset.rateChartEnhanced;
  }
}

// The canvas keeps the colours it was painted with, so a new theme needs a new drawing.
document.addEventListener("qa:themechange", () => {
  destroyRateCharts(document);
  enhanceRateCharts(document);
});
