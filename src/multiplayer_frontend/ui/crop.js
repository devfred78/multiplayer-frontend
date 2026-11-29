export default {
  template: `
    <div style="position: relative; width: 100%; height: 100%; overflow: hidden; touch-action: none; user-select: none;">
      <img ref="image" :src="src" draggable="false" @load="reset"
           style="position: absolute; inset: 0; width: 100%; height: 100%; object-fit: fill;" />
      <div ref="selection"
           style="position: absolute; box-sizing: border-box; border: 2px solid #1d4ed8; background: rgba(29, 78, 216, 0.15); cursor: move;"
           :style="{ left: left + 'px', top: top + 'px', width: side + 'px', height: side + 'px' }"
           @pointerdown="startDrag">
        <div style="position: absolute; right: -7px; bottom: -7px; width: 16px; height: 16px; box-sizing: border-box; background: #1d4ed8; border: 2px solid #ffffff; border-radius: 3px; cursor: nwse-resize;"
             @pointerdown.stop="startResize"></div>
      </div>
    </div>
  `,
  props: {
    src: { type: String, default: '' },
    natural: { type: Array, default: () => [1, 1] },
  },
  data() {
    return {
      left: 0, top: 0, side: 0, display: 0,
      mode: '', startX: 0, startY: 0, startLeft: 0, startTop: 0, startSide: 0,
    };
  },
  computed: {
    scale() {
      const width = this.natural && this.natural[0] ? this.natural[0] : 1;
      return this.display > 0 ? this.display / width : 1;
    },
  },
  mounted() {
    window.addEventListener('pointermove', this.onPointerMove);
    window.addEventListener('pointerup', this.onPointerUp);
    this.$nextTick(() => this.reset());
  },
  beforeUnmount() {
    window.removeEventListener('pointermove', this.onPointerMove);
    window.removeEventListener('pointerup', this.onPointerUp);
  },
  methods: {
    reset() {
      const image = this.$refs.image;
      if (!image) return;
      const box = image.getBoundingClientRect();
      this.display = Math.max(1, box.width);
      const width = this.natural[0] || 1;
      const height = this.natural[1] || 1;
      const imageSide = Math.floor(Math.min(width, height) * 0.8);
      this.left = Math.round(((width - imageSide) / 2) * this.scale);
      this.top = Math.round(((height - imageSide) / 2) * this.scale);
      this.side = Math.max(8, Math.round(imageSide * this.scale));
      this.emitArea();
    },
    startDrag(event) {
      this.start('move', event);
    },
    startResize(event) {
      this.start('resize', event);
    },
    start(mode, event) {
      this.mode = mode;
      this.startX = event.clientX;
      this.startY = event.clientY;
      this.startLeft = this.left;
      this.startTop = this.top;
      this.startSide = this.side;
      event.preventDefault();
    },
    onPointerMove(event) {
      if (!this.mode) return;
      const width = this.natural[0] || 1;
      const height = this.natural[1] || 1;
      const scale = this.scale;
      const dx = (event.clientX - this.startX) / scale;
      const dy = (event.clientY - this.startY) / scale;
      if (this.mode === 'move') {
        const side = this.startSide / scale;
        const x = Math.min(Math.max(this.startLeft / scale + dx, 0), Math.max(0, width - side));
        const y = Math.min(Math.max(this.startTop / scale + dy, 0), Math.max(0, height - side));
        this.left = Math.round(x * scale);
        this.top = Math.round(y * scale);
      } else {
        const x = this.startLeft / scale;
        const y = this.startTop / scale;
        const maximum = Math.max(8, Math.min(width - x, height - y));
        const side = Math.min(Math.max(this.startSide / scale + (dx + dy) / 2, 8), maximum);
        this.side = Math.max(8, Math.round(side * scale));
      }
      this.emitArea();
    },
    onPointerUp() {
      this.mode = '';
    },
    emitArea() {
      const scale = this.scale;
      this.$emit('crop', {
        x: Math.round(this.left / scale),
        y: Math.round(this.top / scale),
        size: Math.round(this.side / scale),
      });
    },
  },
};
