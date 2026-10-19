/** Approved Nexus mark: four interlaced ribbons and a solid rounded diamond. */
export declare const NEXUS_LOGO_VIEWBOX = "0 0 256 256";
export declare const NEXUS_LOGO_RIBBONS: readonly ["M99 44 C105.4 32.7 115.1 26.5 127 27.2 C138.6 27.8 148.7 32.9 158.1 42.6 L184.2 69.8 C191.4 77.3 195.1 83.8 195.7 92.4 C196.6 103.7 191.4 111.8 181.1 117.1 C177.6 118.9 175.2 119.1 172.1 116.1 L120.1 63.7 C111.9 55.3 105.8 49.2 99 44 Z", "M116.6 77.3 C112.5 64.3 101.5 55.4 90.1 56.2 C85.8 56.4 82.8 57.9 80.2 60.5 L34.1 106 C24.5 115.4 22.6 129.2 27.8 142.8 C32.1 154.2 39.5 162.8 48.6 169.5 C46.2 157.2 49.4 147 58.9 137.5 L114.5 81.1 C115.7 79.8 116.3 78.5 116.6 77.3 Z", "M205.1 87.7 C217.8 93.2 227 102.9 230.6 114.9 C234.1 126.6 231.6 139.1 222.9 148.2 L179.5 190.1 C171.9 197.2 162.1 199 153.4 195.1 C146.4 192 141.9 186.1 138.8 181 C137.6 178.9 138.1 177 140.1 174.9 L195.3 120 C206.1 109.3 208.1 99.1 205.1 87.7 Z", "M75.8 134.9 L137.1 196.1 C146.6 205.7 158.2 210.2 172.4 205.1 C163.1 215.9 153.4 223.2 142.6 227.1 C125.7 233.2 109.9 228.4 98.4 217 L64.6 183.5 C57.7 176.7 54.8 166.1 59 155.3 C62.1 147.4 68.8 140.8 75.8 134.9 Z"];
export declare const NEXUS_LOGO_CORE: {
    readonly x: 117.7;
    readonly y: 118.7;
    readonly width: 19.6;
    readonly height: 19.6;
    readonly rx: 4.8;
    readonly transform: "rotate(45 127.5 128.5)";
};
/** NEXUS lettering from the Codex kit (custom outline, single path). */
export declare const NEXUS_LOGO_WORDMARK_VIEWBOX = "0 0 514 84";
export declare const NEXUS_LOGO_WORDMARK = "M0 82V2Q0 0 2 0H10Q17 0 25 7L64 43V1Q64 0 65 0H77Q78 0 78 1V83Q78 84 77 84H65Q64 84 64 83V60L14 14V82Q14 84 12 84H2Q0 84 0 82Z M113 0H179Q181 0 181 2V14H131Q122 14 116 6L113 2Z M113 34H181V48H113Z M113 70H180Q181 70 181 71V83Q181 84 180 84H113Z M214 0H230L299 84H282Z M282 0H299L265 42L256 32Z M242 50H255L231 84H214Z M328 0H342V45C342 63 349 71 366 71C383 71 390 63 390 45V0H404V45C404 71 392 84 366 84C340 84 328 71 328 45Z M506 0H468C446 0 435 9 435 25C435 41 446 48 466 48H483C492 48 496 52 496 59C496 67 491 70 482 70H438V84H483C504 84 514 75 514 59C514 44 504 35 485 35H466C455 35 450 33 450 25C450 18 455 14 467 14H506Z";
/**
 * Light Polar blue from the original "ice" palette. The mark itself now uses
 * NEXUS_LOGO_POLAR below; this stays as the interface accent tint.
 */
export declare const NEXUS_POLAR_MAIN = "#51AAE5";
/**
 * Deep Polar blue for text-bearing surfaces (chat bubble, send button, input
 * focus). Same hue family as the mark, darkened until white text reaches
 * ~4.96:1 — the mark's own blues (#51AAE5 and lighter) only reach ~2.5:1.
 */
export declare const NEXUS_POLAR_DEEP = "#2F72BA";
export declare const NEXUS_LOGO_POLAR: {
    readonly ribbons: readonly [{
        readonly from: "#5DE0F5";
        readonly to: "#2F6FEB";
        readonly x1: 116;
        readonly y1: 29;
        readonly x2: 183;
        readonly y2: 111;
    }, {
        readonly from: "#5DE0F5";
        readonly to: "#2F6FEB";
        readonly x1: 29;
        readonly y1: 161;
        readonly x2: 104;
        readonly y2: 61;
    }, {
        readonly from: "#5DE0F5";
        readonly to: "#2F6FEB";
        readonly x1: 229;
        readonly y1: 101;
        readonly x2: 148;
        readonly y2: 196;
    }, {
        readonly from: "#5DE0F5";
        readonly to: "#2F6FEB";
        readonly x1: 149;
        readonly y1: 226;
        readonly x2: 65;
        readonly y2: 147;
    }];
    readonly core: readonly ["#ffffff", "#9ff0fb"];
    readonly coreEdge: "#2F6FEB";
    readonly wordmark: readonly ["#2F6FEB", "#46A8F0", "#5DE0F5"];
};
/**
 * Mesma marca para fundos claros, um passo mais funda: a cabeça (#1E4FC8) fica
 * em ~6:1 sobre #F4F4F6 e define a forma; a cauda ciano (~2,3:1) só dá o brilho.
 */
export declare const NEXUS_LOGO_POLAR_LIGHT: {
    readonly ribbons: readonly [{
        readonly from: "#33B8E8";
        readonly to: "#1E4FC8";
        readonly x1: 116;
        readonly y1: 29;
        readonly x2: 183;
        readonly y2: 111;
    }, {
        readonly from: "#33B8E8";
        readonly to: "#1E4FC8";
        readonly x1: 29;
        readonly y1: 161;
        readonly x2: 104;
        readonly y2: 61;
    }, {
        readonly from: "#33B8E8";
        readonly to: "#1E4FC8";
        readonly x1: 229;
        readonly y1: 101;
        readonly x2: 148;
        readonly y2: 196;
    }, {
        readonly from: "#33B8E8";
        readonly to: "#1E4FC8";
        readonly x1: 149;
        readonly y1: 226;
        readonly x2: 65;
        readonly y2: 147;
    }];
    readonly core: readonly ["#ffffff", "#6fd8f2"];
    readonly coreEdge: "#1E4FC8";
    readonly wordmark: readonly ["#1E4FC8", "#2884D8", "#33B8E8"];
};
