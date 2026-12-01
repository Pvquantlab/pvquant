/** ECharts — yalnız kullanılan parçalar (16.10 hız turu 4).
 *  Tüm paketi (`import * as echarts from "echarts"`) almak panel parçasını 1,1 MB (gzip 371 KB) yapıyordu;
 *  her kullanıcının ilk panel açılışında indirilip ayrıştırılıyordu. Liste kaynaktan çıkarıldı (seri türleri:
 *  line/bar/scatter/custom; bileşenler: tooltip, legend, dataZoom slider+inside, markLine/ (heatmap + visualMap 04.11 v2.532'de çıktı)
 *  markArea/markPoint, graphic, axisPointer cross). YENİ BİR SERİ TÜRÜ YA DA BİLEŞEN eklenirse buraya da
 *  eklenmeli — eksik bileşen üretimde sessizce çizilmez (test/echarts.test.ts kaynakta tarar). */
import { use as parcalariKaydet } from "echarts/core";   // adı «use» — React kancası sanılmasın
import { BarChart, CustomChart, LineChart, ScatterChart } from "echarts/charts";
import {
  AriaComponent, AxisPointerComponent, DataZoomComponent, GraphicComponent, GridComponent, LegendComponent,
  MarkAreaComponent, MarkLineComponent, MarkPointComponent, TooltipComponent,
} from "echarts/components";   // 29.11 grafik-p0: AriaComponent (aria.enabled + decal desenleri; erişilebilirlik)
import { LabelLayout } from "echarts/features";
import { CanvasRenderer } from "echarts/renderers";

parcalariKaydet([
  LineChart, BarChart, ScatterChart, CustomChart,
  GridComponent, TooltipComponent, AxisPointerComponent, LegendComponent, DataZoomComponent,
  MarkLineComponent, MarkAreaComponent, MarkPointComponent, GraphicComponent, AriaComponent,
  LabelLayout, CanvasRenderer,
]);

export * from "echarts/core";
