// mcover NovaEmby 插件：把「封面工坊」嵌进 NovaEmby 的插件菜单，并提供一键全部换封面与计划任务。
package main

import (
	"bytes"
	"context"
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"net/http"
	"net/url"
	"strings"
	"time"

	"mcover-novaemby/sdk"
)

//go:embed assets/page.html
var assets embed.FS

var httpClient = &http.Client{Timeout: 25 * time.Second}

type settings struct {
	mcoverURL string
	embyURL   string
	apiKey    string
	style     int
	pickMode  string
	animated  bool
	width     int
	height    int
	mainFont  string
}

func readSettings(h *sdk.Host) settings {
	c := h.Config()
	s := settings{
		mcoverURL: strings.TrimRight(strings.TrimSpace(c.String("mcoverUrl")), "/"),
		embyURL:   strings.TrimRight(strings.TrimSpace(c.String("embyUrl")), "/"),
		apiKey:    strings.TrimSpace(c.String("apiKey")),
		style:     int(c.Int("style")),
		pickMode:  strings.TrimSpace(c.String("pickMode")),
		animated:  c.Bool("animated"),
		width:     int(c.Int("width")),
		height:    int(c.Int("height")),
		mainFont:  strings.TrimSpace(c.String("mainFont")),
	}
	if s.style < 1 || s.style > 35 {
		s.style = 32
	}
	if s.width < 100 {
		s.width = 640
	}
	if s.height < 100 {
		s.height = 360
	}
	if s.pickMode == "" {
		s.pickMode = "recent"
	}
	return s
}

func (s settings) ready() error {
	if s.mcoverURL == "" {
		return errors.New("还没有填「封面工坊地址」")
	}
	if s.embyURL == "" {
		return errors.New("还没有填「媒体服务器地址」")
	}
	if s.apiKey == "" {
		return errors.New("还没有填「Emby API 密钥」")
	}
	return nil
}

// call 向封面工坊发请求，返回状态码和原始响应体。
func call(ctx context.Context, method, rawURL string, body any) (int, []byte, error) {
	var rdr io.Reader
	if body != nil {
		b, err := json.Marshal(body)
		if err != nil {
			return 0, nil, err
		}
		rdr = bytes.NewReader(b)
	}
	req, err := http.NewRequestWithContext(ctx, method, rawURL, rdr)
	if err != nil {
		return 0, nil, err
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := httpClient.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer resp.Body.Close()
	raw, _ := io.ReadAll(io.LimitReader(resp.Body, 8<<20))
	return resp.StatusCode, raw, nil
}

func apiErrorText(status int, raw []byte) string {
	var e struct {
		Detail json.RawMessage `json:"detail"`
	}
	if json.Unmarshal(raw, &e) == nil && len(e.Detail) > 0 {
		var s string
		if json.Unmarshal(e.Detail, &s) == nil && s != "" {
			return s
		}
		return string(e.Detail)
	}
	if t := strings.TrimSpace(string(raw)); t != "" && len(t) < 300 {
		return t
	}
	return fmt.Sprintf("HTTP %d", status)
}

type jobItem struct {
	Library string  `json:"library"`
	ID      string  `json:"id"`
	Status  string  `json:"status"`
	Elapsed float64 `json:"elapsed"`
	Error   string  `json:"error"`
}

type jobInfo struct {
	OK      bool      `json:"ok"`
	JobID   string    `json:"job_id"`
	Status  string    `json:"status"`
	Total   int       `json:"total"`
	Done    int       `json:"done"`
	Current string    `json:"current"`
	Error   string    `json:"error"`
	Items   []jobItem `json:"items"`
}

func startJob(ctx context.Context, s settings, libraryIDs []string) (string, error) {
	if err := s.ready(); err != nil {
		return "", err
	}
	payload := map[string]any{
		"url":       s.embyURL,
		"api_key":   s.apiKey,
		"style":     s.style,
		"animated":  s.animated,
		"width":     s.width,
		"height":    s.height,
		"pick_mode": s.pickMode,
		"upload":    true,
	}
	if s.mainFont != "" {
		payload["main_font"] = s.mainFont
	}
	if len(libraryIDs) > 0 {
		payload["library_ids"] = libraryIDs
	}
	code, raw, err := call(ctx, http.MethodPost, s.mcoverURL+"/api/emby/apply-all", payload)
	if err != nil {
		return "", fmt.Errorf("调用封面工坊失败：%v", err)
	}
	if code != http.StatusOK {
		return "", fmt.Errorf("封面工坊拒绝了请求（%d）：%s", code, apiErrorText(code, raw))
	}
	var out struct {
		JobID string `json:"job_id"`
	}
	if err := json.Unmarshal(raw, &out); err != nil || out.JobID == "" {
		return "", errors.New("封面工坊没有返回任务号")
	}
	return out.JobID, nil
}

func getJob(ctx context.Context, s settings, jobID string) (*jobInfo, int, error) {
	code, raw, err := call(ctx, http.MethodGet, s.mcoverURL+"/api/emby/jobs/"+url.PathEscape(jobID), nil)
	if err != nil {
		return nil, 0, err
	}
	if code != http.StatusOK {
		return nil, code, errors.New(apiErrorText(code, raw))
	}
	var job jobInfo
	if err := json.Unmarshal(raw, &job); err != nil {
		return nil, code, err
	}
	return &job, code, nil
}

// ───── 路由 ─────

func handlePage(h *sdk.Host, r *sdk.Request) *sdk.Response {
	b, err := assets.ReadFile("assets/page.html")
	if err != nil {
		return sdk.Text(http.StatusInternalServerError, "页面缺失："+err.Error())
	}
	return sdk.Bytes(http.StatusOK, "text/html; charset=utf-8", b)
}

func handleStatus(h *sdk.Host, r *sdk.Request) *sdk.Response {
	s := readSettings(h)
	out := map[string]any{
		"url":        s.mcoverURL,
		"embyUrl":    s.embyURL,
		"configured": s.ready() == nil,
		"style":      s.style,
		"pickMode":   s.pickMode,
		"animated":   s.animated,
		"width":      s.width,
		"height":     s.height,
		"healthy":    false,
	}
	if s.mcoverURL == "" {
		out["error"] = "还没有填「封面工坊地址」"
		return sdk.JSON(http.StatusOK, out)
	}
	ctx, cancel := context.WithTimeout(r.Context, 8*time.Second)
	defer cancel()

	code, raw, err := call(ctx, http.MethodGet, s.mcoverURL+"/api/health", nil)
	if err != nil {
		out["error"] = "连不上封面工坊：" + err.Error()
		return sdk.JSON(http.StatusOK, out)
	}
	if code != http.StatusOK {
		out["error"] = fmt.Sprintf("封面工坊返回 %d：%s", code, apiErrorText(code, raw))
		return sdk.JSON(http.StatusOK, out)
	}
	var health struct {
		OK     bool `json:"ok"`
		FFmpeg bool `json:"ffmpeg"`
		Styles int  `json:"styles"`
	}
	if err := json.Unmarshal(raw, &health); err != nil || !health.OK {
		out["error"] = "封面工坊健康检查没通过"
		return sdk.JSON(http.StatusOK, out)
	}
	out["healthy"] = true
	out["styles"] = health.Styles
	out["ffmpeg"] = health.FFmpeg

	var fonts struct {
		Fonts []struct {
			Key string `json:"key"`
		} `json:"fonts"`
	}
	if c2, raw2, err2 := call(ctx, http.MethodGet, s.mcoverURL+"/api/fonts", nil); err2 == nil && c2 == http.StatusOK {
		if json.Unmarshal(raw2, &fonts) == nil {
			out["fonts"] = len(fonts.Fonts)
		}
	}
	return sdk.JSON(http.StatusOK, out)
}

func handleRefresh(h *sdk.Host, r *sdk.Request) *sdk.Response {
	s := readSettings(h)
	var req struct {
		LibraryIDs []string `json:"libraryIds"`
	}
	if len(r.Body) > 0 {
		_ = json.Unmarshal(r.Body, &req)
	}
	ctx, cancel := context.WithTimeout(r.Context, 20*time.Second)
	defer cancel()
	jobID, err := startJob(ctx, s, req.LibraryIDs)
	if err != nil {
		return sdk.JSON(http.StatusBadRequest, map[string]any{"error": err.Error()})
	}
	h.Info("已开始全部媒体库换封面", "job", jobID)
	return sdk.JSON(http.StatusOK, map[string]any{"ok": true, "jobId": jobID})
}

func handleJob(h *sdk.Host, r *sdk.Request) *sdk.Response {
	s := readSettings(h)
	if s.mcoverURL == "" {
		return sdk.JSON(http.StatusBadRequest, map[string]any{"error": "还没有填「封面工坊地址」"})
	}
	ctx, cancel := context.WithTimeout(r.Context, 15*time.Second)
	defer cancel()
	job, code, err := getJob(ctx, s, r.Params["id"])
	if err != nil {
		status := http.StatusBadGateway
		if code == http.StatusNotFound {
			status = http.StatusNotFound
		}
		return sdk.JSON(status, map[string]any{"error": err.Error()})
	}
	return sdk.JSON(http.StatusOK, job)
}

func handleCancel(h *sdk.Host, r *sdk.Request) *sdk.Response {
	s := readSettings(h)
	if s.mcoverURL == "" {
		return sdk.JSON(http.StatusBadRequest, map[string]any{"error": "还没有填「封面工坊地址」"})
	}
	ctx, cancel := context.WithTimeout(r.Context, 15*time.Second)
	defer cancel()
	code, raw, err := call(ctx, http.MethodPost,
		s.mcoverURL+"/api/emby/jobs/"+url.PathEscape(r.Params["id"])+"/cancel", nil)
	if err != nil {
		return sdk.JSON(http.StatusBadGateway, map[string]any{"error": err.Error()})
	}
	if code != http.StatusOK {
		return sdk.JSON(code, map[string]any{"error": apiErrorText(code, raw)})
	}
	return sdk.JSON(http.StatusOK, map[string]any{"ok": true})
}

// runRefreshTask 计划任务：一次全部媒体库换封面，轮询进度直到结束。
func runRefreshTask(h *sdk.Host, t *sdk.Task) (string, error) {
	s := readSettings(h)
	if err := s.ready(); err != nil {
		return "", sdk.Skip(err.Error())
	}
	startCtx, startCancel := context.WithTimeout(context.Background(), 30*time.Second)
	jobID, err := startJob(startCtx, s, nil)
	startCancel()
	if err != nil {
		return "", err
	}
	h.Info("计划任务：开始全部媒体库换封面", "job", jobID)

	failures := 0
	for {
		select {
		case <-t.Context.Done():
			cctx, ccancel := context.WithTimeout(context.Background(), 5*time.Second)
			_, _, _ = call(cctx, http.MethodPost, s.mcoverURL+"/api/emby/jobs/"+url.PathEscape(jobID)+"/cancel", nil)
			ccancel()
			return "", t.Context.Err()
		case <-time.After(2 * time.Second):
		}

		ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
		job, code, err := getJob(ctx, s, jobID)
		cancel()
		if err != nil {
			failures++
			if code == http.StatusNotFound || failures > 30 {
				return "", fmt.Errorf("查询任务进度失败：%v", err)
			}
			continue
		}
		failures = 0
		if job.Total > 0 {
			t.Progress(math.Min(100, float64(job.Done)/float64(job.Total)*100))
		}
		if job.Status == "running" {
			continue
		}
		return jobSummary(job), nil
	}
}

func jobSummary(job *jobInfo) string {
	if job.Total <= 0 {
		for _, it := range job.Items {
			if it.Status != "pending" {
				job.Total++
			}
		}
	}
	failed := make([]string, 0, 4)
	for _, it := range job.Items {
		if it.Status == "failed" {
			failed = append(failed, it.Library)
		}
	}
	msg := fmt.Sprintf("已处理 %d/%d 个媒体库", job.Done, job.Total)
	if len(failed) > 0 {
		msg += fmt.Sprintf("，%d 个失败（%s）", len(failed), strings.Join(failed, "、"))
	}
	if job.Status == "cancelled" {
		msg += "，任务被取消"
	}
	return msg
}

func main() {
	sdk.Run(&sdk.Plugin{
		OnInit: func(h *sdk.Host) error {
			s := readSettings(h)
			h.Info("封面工坊插件已启动", "mcover", s.mcoverURL, "style", s.style, "pickMode", s.pickMode)
			return nil
		},
		OnConfigure: func(h *sdk.Host, cfg sdk.Config) error {
			u := strings.TrimSpace(cfg.String("mcoverUrl"))
			if u != "" && !strings.HasPrefix(u, "http://") && !strings.HasPrefix(u, "https://") {
				return errors.New("封面工坊地址要以 http:// 或 https:// 开头")
			}
			e := strings.TrimSpace(cfg.String("embyUrl"))
			if e != "" && !strings.HasPrefix(e, "http://") && !strings.HasPrefix(e, "https://") {
				return errors.New("媒体服务器地址要以 http:// 或 https:// 开头")
			}
			return nil
		},
		Routes: map[string]sdk.HandlerFunc{
			"GET /api/mcover/page":                 handlePage,
			"GET /api/mcover/status":               handleStatus,
			"POST /api/mcover/refresh":             handleRefresh,
			"GET /api/mcover/refresh/{id}":         handleJob,
			"POST /api/mcover/refresh/{id}/cancel": handleCancel,
		},
		Tasks: map[string]sdk.TaskFunc{
			"Refresh": runRefreshTask,
		},
	})
}
