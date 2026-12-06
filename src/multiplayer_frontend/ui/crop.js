// Square selection frame drawn over the original image.
//
// Dragging and resizing are handled entirely in the browser: the frame is
// moved locally on every pointer event, so the display never waits for a
// server round trip. The selected area is only sent back to Python when the
// pointer is released, since the cropped image is built on validation.
//
// The frame is positioned in percentages of the image dimensions. Its display
// size therefore follows the browser's scaling of the picture, whatever the
// number of pixels of the original file.
export default {
  template: `
    <div ref="frame" style="position: relative; width: 100%; overflow: hidden; touch-action: none; user-select: none; -webkit-user-select: none; line-height: 0;">
      <img ref="image" :src="src" draggable="false" style="display: block; width: 100%; height: auto; pointer-events: none;" />
      <div :style="frameStyle" @pointerdown.stop="startMove">
        <div v-for="corner in corners" :key="corner"
             :style="handleStyle(corner)"
             @pointerdown.stop="startResize(corner, $event)"></div>
      </div>
    </div>
  `,
  props: {
    src: { type: String, default: '' },
    natural: { type: Array, default: () => [1, 1] },
    area: { type: Array, default: () => [0, 0, 1] },
  },
  data() {
    return {
      corners: ['nw', 'ne', 'sw', 'se'],
      current: [...this.area],
      mode: '', startX: 0, startY: 0, startArea: [0, 0, 1],
    };
  },
  computed: {
    frameStyle() {
      const width = this.natural[0] || 1;
      const height = this.natural[1] || 1;
      const [x, y, size] = this.current;
      return {
        position: 'absolute',
        boxSizing: 'border-box',
        border: '2px solid #1d4ed8',
        background: 'rgba(29, 78, 216, 0.15)',
        cursor: 'move',
        left: (100 * x / width) + '%',
        top: (100 * y / height) + '%',
        width: (100 * size / width) + '%',
        height: (100 * size / height) + '%',
      };
    },
  },
  mounted() {
    window.addEventListener('pointermove', this.onPointerMove);
    window.addEventListener('pointerup', this.onPointerUp);
    window.addEventListener('pointercancel', this.onPointerUp);
  },
  beforeUnmount() {
    window.removeEventListener('pointermove', this.onPointerMove);
    window.removeEventListener('pointerup', this.onPointerUp);
    window.removeEventListener('pointercancel', this.onPointerUp);
  },
  methods: {
    // Pixels of the displayed image per pixel of the original file. Read at
    // each event: the image may have been resized since the previous one.
    scale() {
      const image = this.$refs.image;
      const width = this.natural[0] || 1;
      const display = image ? image.getBoundingClientRect().width : 0;
      return display > 0 ? display / width : 1;
    },
    // Handles sit inside the frame corners: they stay reachable even when the
    // frame touches the edges of the image.
    handleStyle(corner) {
      const style = {
        position: 'absolute',
        width: '14px',
        height: '14px',
        boxSizing: 'border-box',
        background: '#1d4ed8',
        border: '2px solid #ffffff',
        borderRadius: '3px',
        cursor: corner === 'nw' || corner === 'se' ? 'nwse-resize' : 'nesw-resize',
      };
      style[corner.includes('w') ? 'left' : 'right'] = '2px';
      style[corner.includes('n') ? 'top' : 'bottom'] = '2px';
      return style;
    },
    start(mode, event) {
      if (event.button !== undefined && event.button !== 0) return;
      // Prevent the browser from starting a text/image selection: without
      // this the whole picture gets a translucent blue selection highlight.
      event.preventDefault();
      this.mode = mode;
      this.startX = event.clientX;
      this.startY = event.clientY;
      this.startArea = [...this.current];
    },
    startMove(event) {
      this.start('move', event);
    },
    startResize(corner, event) {
      this.start(corner, event);
    },
    onPointerMove(event) {
      if (!this.mode) return;
      event.preventDefault();
      const [x, y, size] = this.startArea;
      const scale = this.scale();
      const dx = (event.clientX - this.startX) / scale;
      const dy = (event.clientY - this.startY) / scale;
      const width = this.natural[0] || 1;
      const height = this.natural[1] || 1;
      if (this.mode === 'move') {
        this.current = [
          Math.min(Math.max(x + dx, 0), Math.max(0, width - size)),
          Math.min(Math.max(y + dy, 0), Math.max(0, height - size)),
          size,
        ];
        return;
      }
      this.current = this.resized(x, y, size, dx, dy, width, height);
    },
    resized(x, y, size, dx, dy, width, height) {
      // Each corner keeps the opposite corner fixed and stays inside the
      // image, so the square can never extend beyond the picture.
      const limits = {
        nw: [Math.min(x + size, y + size), x + size, y + size],
        ne: [Math.min(width - x, y + size), x, y + size],
        sw: [Math.min(x + size, height - y), x + size, y],
        se: [Math.min(width - x, height - y), x, y],
      };
      const changes = {
        nw: -(dx + dy) / 2,
        ne: (dx - dy) / 2,
        sw: (-dx + dy) / 2,
        se: (dx + dy) / 2,
      };
      const [maximum, fixedX, fixedY] = limits[this.mode];
      const upper = Math.max(1, maximum);
      const side = Math.min(Math.max(size + changes[this.mode], 1), upper);
      return [fixedX - (fixedX - x) * side / size,
              fixedY - (fixedY - y) * side / size, side];
    },
    onPointerUp() {
      if (!this.mode) return;
      this.mode = '';
      this.$emit('crop', {
        x: Math.round(this.current[0]),
        y: Math.round(this.current[1]),
        size: Math.round(this.current[2]),
      });
    },
  },
};
