package main

import (
	"os"
	"path/filepath"
	"sort"
	"strings"
)

const Portrait = "portrait"

// In-game three-letter IDs -> display names. Folders with other codes show "Unnamed XXX"
// and can be renamed inside the app.
var Names = map[string]string{
	"AEN": "Android 18", "AEP": "Android 18 (Casual)", "ASN": "Android 16",
	"AVN": "Android 17 (Ranger)", "AVP": "Android 17",
	"BDN": "Bardock", "BLN": "Bulma", "BRS": "Broly (DBZ)", "BSN": "Beerus", "BTN": "Burter",
	"BUK": "Kid Buu", "BUN": "Majin Buu", "CEN": "Cell", "CLF": "Cooler", "CZN": "Chiaotzu",
	"DGF": "Goku (Daima)", "ESF": "Broly (DBS)", "EST": "Broly (DBS)", "FRN": "Frieza",
	"GBR": "Goku Black", "GDN": "Guldo", "GFF": "Gogeta (Super Saiyan 4)", "GGL": "Gotenks ghost",
	"GHT": "Teen Gohan", "GHU": "Adult Gohan",
	"GKB": "Goku (SSGSS)", "GKD": "Goku (Base form, intro)", "GKL": "Goku (Super Saiyan 3)",
	"GKN": "Goku", "GKS": "Goku (Super Saiyan)", "GNN": "Ginyu", "GSN": "Great Saiyaman (Gohan)",
	"GTL": "Gotenks", "HTN": "Hit", "JCN": "Jeice", "JND": "Giant Janemba", "JNN": "Janemba",
	"JRN": "Jiren", "KAN": "Kefla", "KEN": "Caulifla", "KFS": "Kefla", "KRN": "Krillin",
	"KSO": "Elder Kai", "KSN": "Supreme Kai", "CHN": "Cheelai", "GON": "Goten", "MGK": "Goku (Ultra Instinct)", "MGS": "Goku (Ultra Instinct)",
	"MTF": "Master Roshi", "MTN": "Master Roshi", "NHY": "Gogeta (SSGSS)", "NPN": "Nappa",
	"OSM": "Super Baby 2", "PCN": "Piccolo", "SGN": "Goku (GT)", "TNN": "Tien",
	"TOA": "Android 21 (Evil)", "TON": "Android 21", "TOP": "Android 21 (Lab coat)",
	"TOZ": "Android 21 (Good)", "TRS": "Future Trunks", "VDL": "Videl (Pigtails)", "VDN": "Videl",
	"VGB": "Vegeta (SSGSS)", "VGN": "Vegeta", "VGS": "Vegeta (Super Saiyan)",
	"VTB": "Vegito (SSGSS)", "YMN": "Yamcha", "ZMB": "Fused Zamasu",
}

// folders that hold shared game data, not a character
var notCharacters = map[string]bool{"CMN": true}

var modelExt = []string{".gltf", ".glb", ".fbx"}
var imgExt = []string{".png", ".jpg", ".jpeg", ".dds", ".tga"}

type variant struct {
	Name    string `json:"name"`
	Preview string `json:"preview"`
}

type character struct {
	Code     string          `json:"code"`
	Name     string          `json:"name"`
	Portrait string          `json:"portrait"`
	Folder   string          `json:"folder"`
	Models   []string        `json:"models"`
	Variants []variant       `json:"variants"`
	Textures map[string]bool `json:"textures"`
}

func hasExt(name string, exts []string) bool {
	low := strings.ToLower(name)
	for _, e := range exts {
		if strings.HasSuffix(low, e) {
			return true
		}
	}
	return false
}

func findTex(paths []string, suffix, prefer string) string {
	best, bestScore := "", 1<<30
	for _, p := range paths {
		stem := strings.ToLower(strings.TrimSuffix(filepath.Base(p), filepath.Ext(p)))
		if !strings.HasSuffix(stem, suffix) {
			continue
		}
		score := 1
		if strings.HasSuffix(strings.ToLower(p), ".png") {
			score = 0
		}
		if prefer != "" {
			for _, part := range strings.Split(filepath.ToSlash(p), "/") {
				if strings.EqualFold(part, prefer) {
					score -= 10
				}
			}
		}
		if score < bestScore {
			best, bestScore = p, score
		}
	}
	return best
}

func scanLibrary(root string) map[string]any {
	root = filepath.Clean(strings.TrimSpace(root))
	entries, err := os.ReadDir(root)
	if root == "" || err != nil {
		return map[string]any{"ok": false, "error": "Folder not found", "characters": []any{}}
	}
	out := []*character{}
	for _, e := range entries {
		if !e.IsDir() {
			continue
		}
		name := e.Name()
		if notCharacters[strings.ToUpper(name)] {
			continue
		}
		cdir := filepath.Join(root, name)
		var models, imgs []string
		colors := map[string]bool{}
		_ = filepath.WalkDir(cdir, func(p string, d os.DirEntry, err error) error {
			if err != nil {
				return nil
			}
			if d.IsDir() {
				if strings.HasPrefix(strings.ToLower(d.Name()), "color") {
					colors[d.Name()] = true
				}
				return nil
			}
			low := strings.ToLower(d.Name())
			if hasExt(low, modelExt) && !strings.Contains(low, "anim") && !strings.Contains(low, "pose") && !strings.Contains(low, "camera") {
				rel, _ := filepath.Rel(cdir, p)
				models = append(models, rel)
			} else if hasExt(low, imgExt) {
				imgs = append(imgs, p)
			}
			return nil
		})
		if len(models) == 0 {
			continue
		}
		var own []string
		for _, m := range models {
			if strings.HasPrefix(strings.ToLower(filepath.Base(m)), strings.ToLower(name)+"_") {
				own = append(own, m)
			}
		}
		if len(own) > 0 {
			models = own
		}
		names := make([]string, 0, len(colors))
		for c := range colors {
			names = append(names, c)
		}
		sort.Strings(names)
		var vars []variant
		if len(names) == 0 {
			names = []string{""}
		}
		for _, c := range names {
			base := findTex(imgs, "_base", c)
			v := variant{Name: c, Preview: ""}
			if v.Name == "" {
				v.Name = "Default"
			}
			if hasExt(base, []string{".png", ".jpg", ".jpeg", ".dds"}) {
				v.Preview = base
			}
			vars = append(vars, v)
		}
		portrait := ""
		for _, ext := range []string{".png", ".jpg", ".jpeg"} {
			p := filepath.Join(cdir, Portrait+ext)
			if fi, err := os.Stat(p); err == nil && !fi.IsDir() {
				portrait = p
			}
		}
		tex := map[string]bool{}
		for _, k := range [][2]string{{"base", "_base"}, {"sss", "_sss"}, {"ilm", "_ilm"}, {"detail", "_detail"}, {"decal", "_decal"}} {
			tex[k[0]] = findTex(imgs, k[1], "") != ""
		}
		out = append(out, &character{
			Code: name, Name: Names[strings.ToUpper(name)], Portrait: portrait, Folder: cdir,
			Models: models, Variants: vars, Textures: tex,
		})
	}
	// variants without their own textures (e.g. MTF) use a sibling's colours (MTN)
	for _, c := range out {
		if c.Textures["base"] || c.Textures["ilm"] {
			continue
		}
		for _, s := range out {
			if s != c && strings.EqualFold(s.Code[:min(2, len(s.Code))], c.Code[:min(2, len(c.Code))]) && s.Textures["ilm"] {
				c.Variants, c.Textures = s.Variants, s.Textures
				break
			}
		}
	}
	return map[string]any{"ok": true, "root": root, "characters": out}
}
