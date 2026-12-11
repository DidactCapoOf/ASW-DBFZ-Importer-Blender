package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"image"
	"image/color"
	"image/png"
	"os"
)

// ddsThumbnail makes a small PNG preview of a DXT1/DXT3/DXT5 or 32-bit DDS texture by
// sampling one pixel per block (fast: never decodes the whole texture).
func ddsThumbnail(path string, maxSize int) ([]byte, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	if len(data) < 128 || string(data[:4]) != "DDS " {
		return nil, errors.New("not a DDS file")
	}
	h := int(binary.LittleEndian.Uint32(data[12:]))
	w := int(binary.LittleEndian.Uint32(data[16:]))
	pfFlags := binary.LittleEndian.Uint32(data[80:])
	fourcc := string(data[84:88])
	bpp := binary.LittleEndian.Uint32(data[88:])
	off := 128
	if fourcc == "DX10" {
		if len(data) < 148 {
			return nil, errors.New("bad DDS")
		}
		f := binary.LittleEndian.Uint32(data[128:])
		off += 20
		switch f {
		case 71, 72:
			fourcc = "DXT1"
		case 74, 75:
			fourcc = "DXT3"
		case 77, 78:
			fourcc = "DXT5"
		case 87, 91:
			fourcc = "BGRA"
		case 28, 29:
			fourcc = "RGBA"
		default:
			return nil, errors.New("unsupported DDS format")
		}
	} else if pfFlags&4 == 0 && bpp == 32 {
		fourcc = "BGRA"
	}
	var img *image.RGBA
	switch fourcc {
	case "DXT1", "DXT3", "DXT5":
		bs := 16
		if fourcc == "DXT1" {
			bs = 8
		}
		bw, bh := max(1, (w+3)/4), max(1, (h+3)/4)
		step := max(1, (bw+maxSize-1)/maxSize)
		tw, th := (bw+step-1)/step, (bh+step-1)/step
		img = image.NewRGBA(image.Rect(0, 0, tw, th))
		for ty := 0; ty < th; ty++ {
			for tx := 0; tx < tw; tx++ {
				p := off + ((ty*step)*bw+tx*step)*bs + bs - 8
				if p+8 > len(data) {
					continue
				}
				c0 := binary.LittleEndian.Uint16(data[p:])
				c1 := binary.LittleEndian.Uint16(data[p+2:])
				bits := binary.LittleEndian.Uint32(data[p+4:])
				k := (bits >> 10) & 3 // pixel (1,1) of the block
				a, b := rgb565(c0), rgb565(c1)
				var col [3]int
				switch {
				case k == 0:
					col = a
				case k == 1:
					col = b
				case fourcc == "DXT1" && c0 <= c1:
					if k == 2 {
						col = [3]int{(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2}
					}
				case k == 2:
					col = [3]int{(2*a[0] + b[0]) / 3, (2*a[1] + b[1]) / 3, (2*a[2] + b[2]) / 3}
				default:
					col = [3]int{(a[0] + 2*b[0]) / 3, (a[1] + 2*b[1]) / 3, (a[2] + 2*b[2]) / 3}
				}
				img.Set(tx, ty, color.RGBA{uint8(col[0]), uint8(col[1]), uint8(col[2]), 255})
			}
		}
	case "BGRA", "RGBA":
		step := max(1, (w+maxSize-1)/maxSize)
		tw, th := (w+step-1)/step, (h+step-1)/step
		img = image.NewRGBA(image.Rect(0, 0, tw, th))
		for ty := 0; ty < th; ty++ {
			for tx := 0; tx < tw; tx++ {
				i := off + ((ty*step)*w+tx*step)*4
				if i+4 > len(data) {
					continue
				}
				r, g, b := data[i+2], data[i+1], data[i]
				if fourcc == "RGBA" {
					r, b = b, r
				}
				img.Set(tx, ty, color.RGBA{r, g, b, 255})
			}
		}
	default:
		return nil, errors.New("unsupported DDS format")
	}
	var buf bytes.Buffer
	if err := png.Encode(&buf, img); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func rgb565(c uint16) [3]int {
	r := int(c>>11) & 31
	g := int(c>>5) & 63
	b := int(c) & 31
	return [3]int{r<<3 | r>>2, g<<2 | g>>4, b<<3 | b>>2}
}
