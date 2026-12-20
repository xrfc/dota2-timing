"""Optional real-browser acceptance checks; Playwright is a learning-only test dependency."""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def range_value(page, selector: str, value: int) -> None:
    page.locator(selector).evaluate(
        "(element, value) => { element.value = value; "
        "element.dispatchEvent(new Event('input', {bubbles:true})); }",
        value,
    )


def check_page(page, output: Path) -> None:
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(output.as_uri())
    data = json.loads(page.locator("#learning-data").text_content())
    workflows = [task for task in data["tasks"] if task["id"].startswith("W")]
    expected_workflow = f"{sum(task['status'] == 'done' for task in workflows)} / {len(workflows)}"
    practice_count = sum(task["track"] == "learning" for task in data["tasks"])
    expected_practice = f"0 / {practice_count}"
    component_count = len(data["components"])
    expect(page.locator("#workflow-count")).to_have_text(expected_workflow)
    expect(page.locator("#task-count")).to_have_text(expected_practice)
    expect(page.locator("[data-component]")).to_have_count(component_count)

    page.locator('[data-component="dataset"]').click()
    page.locator("#learn-component").check()
    expect(page.locator("#personal-count")).to_have_text(f"1 / {component_count}")
    expect(page.locator("#task-count")).to_have_text(expected_practice)
    page.locator("#next-task").click()
    note = "</textarea><script>window.injected=true</script>因果时间边界"
    page.locator("#task-note").fill(note)
    page.locator("#review-task").check()
    expect(page.locator("#task-note")).to_have_value(note)
    assert page.evaluate("window.injected === undefined")
    expect(page.locator("#task-count")).to_have_text(expected_practice)
    page.locator('[data-filter="ready"]').click()
    expect(page.locator('#task-list [data-task="L01"]')).to_be_visible()
    page.locator('[data-filter="done"]').click()
    expect(page.locator("#task-list [data-task]")).to_have_count(0)
    page.locator('[data-filter="all"]').click()
    page.locator("#search").fill("L09")
    expect(page.locator('#task-list [data-task="L09"]')).to_be_visible()
    page.locator('#task-list [data-task="L09"]').click()
    expect(page.locator("#task-detail")).to_contain_text("L09")

    page.locator('[data-view="choices"]').click()
    expect(page.locator(".choice-card")).to_have_count(len(data["choices"]))
    page.locator("#search").fill("Python")
    expect(page.locator("#choice-python")).to_be_visible()
    page.locator('[data-view="lab"]').click()
    expect(page.locator("#asof-results")).to_contain_text("金币：1200")
    range_value(page, "#max-age", 1)
    expect(page.locator("#asof-results").locator(".asof-result").first).to_contain_text(
        "金币：缺失"
    )
    range_value(page, "#cutoff", 590)
    expect(page.locator("#asof-results")).to_contain_text("金币：0")
    page.locator("#missing-gold").check()
    expect(page.locator("#asof-results")).to_contain_text("没有历史观测")
    page.locator("#split-window").click()
    expect(page.locator("#split-result")).to_contain_text("6 / 6 场")
    page.locator("#split-group").click()
    expect(page.locator("#split-result")).to_contain_text("0 / 6 场")
    expect(page.locator("#fit-result strong").first).to_have_text("200.00")
    range_value(page, "#holdout", 2000)
    expect(page.locator("#fit-result strong").first).to_have_text("200.00")
    page.locator("#fit-all").click()
    expect(page.locator("#fit-result strong").first).to_have_text("650.00")

    with page.expect_download() as captured:
        page.locator("#export-progress").click()
    record = json.loads(Path(captured.value.path()).read_text(encoding="utf-8"))
    assert record["learned_components"] == ["dataset"]
    assert record["reviewed_tasks"] == ["L01"]
    assert record["notes"]["L01"] == note
    assert "engineering_status" not in record
    record["learned_components"] = ["ingest", "dataset"]
    page.locator("#progress-file").set_input_files(
        {
            "name": "record.json",
            "mimeType": "application/json",
            "buffer": json.dumps(record).encode(),
        }
    )
    expect(page.locator("#personal-count")).to_have_text(f"2 / {component_count}")
    expect(page.locator("#task-count")).to_have_text(expected_practice)
    page.locator("#progress-file").set_input_files(
        {"name": "bad.json", "mimeType": "application/json", "buffer": b"{}"}
    )
    expect(page.locator("#toast")).to_contain_text("格式不正确")
    expect(page.locator("#personal-count")).to_have_text(f"2 / {component_count}")

    page.reload()
    expect(page.locator("#personal-count")).to_have_text(f"2 / {component_count}")
    page.locator("#next-task").click()
    expect(page.locator("#task-note")).to_have_value(note)
    page.locator('[data-view="architecture"]').click()
    screenshots = ROOT / "output" / "screenshots"
    screenshots.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(screenshots / "desktop.png"), full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    for view in ("path", "choices", "lab", "architecture"):
        page.locator(f'[data-view="{view}"]').click()
        expect(page.locator("#export-progress")).to_be_visible()
        expect(page.locator("#import-progress")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), view
    page.screenshot(path=str(screenshots / "mobile.png"), full_page=True)
    assert not errors, errors


def check_wave_lesson(browser) -> None:
    """Read the answer sheet from disk in a separate context, without a practice server."""
    lesson = (ROOT / "exercises/transfer-waves.html").as_uri()
    screenshots = ROOT / "output" / "screenshots"
    screenshots.mkdir(parents=True, exist_ok=True)
    for width, height in ((1440, 960), (1280, 900), (768, 1024), (390, 844), (320, 740)):
        touch = width <= 768
        context = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=touch,
            has_touch=touch,
        )
        page = context.new_page()
        errors = []
        requests = []
        page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
        page.on("request", lambda request, requests=requests: requests.append(request.url))
        page.goto(lesson)
        expect(page.locator("#sheet")).to_have_value("502-46")
        expect(page.locator("#finding")).to_contain_text("610 单位")
        expect(page.locator("#stat")).to_contain_text("5 次提前、9 次较晚、4 次准时")
        if width in (1440, 390):
            page.screenshot(path=str(screenshots / f"waves-{width}.png"), full_page=True)
        click = page.tap if touch else page.click
        click("#edge")
        expect(page.locator("#trial")).to_contain_text("靠近 110 单位，刚好接到")
        marked = page.locator("#virtual").get_attribute("cx")
        if touch:
            click("#outside")
        else:
            page.locator("#distance").press("ArrowRight")
        assert marked != page.locator("#virtual").get_attribute("cx")
        expect(page.locator("#trial")).to_contain_text("超出 1 单位")
        expect(page.locator("#fact")).to_have_text("不能")
        expect(page.locator("#lane-text")).to_contain_text("超出接线范围 110")
        click("#restore")
        expect(page.locator("#value")).to_have_text("610")
        for name, count in (("onTime", 4), ("yes", 18), ("no", 2), ("right", 24), ("missing", 4)):
            click(f'[data-kind="{name}"]')
            expect(page.locator("#sheet option")).to_have_count(count)
        click('[data-target="510-2140"]')
        expect(page.locator("#clock-text")).to_contain_text("早 4 秒")
        expect(page.locator("#lane-text")).to_contain_text("274 单位")
        click('[data-target="508-2140"]')
        expect(page.locator("#trial")).to_contain_text("超出 1 单位")
        click('[data-target="517-2140"]')
        expect(page.locator("#fact")).to_have_text("不能")
        expect(page.locator("#measure")).to_be_hidden()
        click("#second")
        expect(page.locator("#fact")).to_have_text("能")
        expect(page.locator("#estimate")).to_have_text("不能")
        click('[data-target="516-46"]')
        expect(page.locator("#finding")).to_contain_text("缺本人站位")
        expect(page.locator("#measure")).to_be_hidden()
        click('[data-target="524-46"]')
        expect(page.locator("#figures")).to_be_hidden()
        expect(page.locator("#fact")).to_have_text("未知")
        expect(page.locator("#lane-plot svg")).to_have_count(0)
        click("#previous")
        click("#next")
        expect(page.locator("#sheet")).to_have_value("524-46")
        click("#records-panel summary")
        check_all_wave_windows(page)
        assert requests == [lesson] and not errors, (width, requests, errors)
        context.close()


def check_all_wave_windows(page) -> None:
    # Check both seconds of each of the 48 pairs, including the only missing position.
    result = page.evaluate(
        """() => {
        const $=id=>document.getElementById(id), rows=JSON.parse($("records").textContent);
        const answers={yes:"能",no:"不能",unknown:"未知"};
        const counts={position:0,other:0};
        for (const r of rows) {
          if (!r.offset) {
            $("sheet").value=r.match+"-"+r.second;
            $("sheet").dispatchEvent(new Event("change"));
          } else $("second").click();
          const check=(ok,why)=>{
            if (!ok) throw Error([innerWidth,r.match,r.second,why].join("/"));
          };
          check($("fact").textContent===answers[r.outcome],"answer");
          check($("estimate").textContent===answers[r.prediction],"forecast");
          check(r.evidence.every(x=>$("facts").textContent.includes(x[3])),"evidence");
          check($("facts").querySelectorAll("code").length===r.evidence.length,"stale evidence");
          check($("figures").hidden===!r.hero,"missing observation");
          check(!$("measure").hidden===(r.evidence.length===3),"missing position");
          if (r.evidence.length===3) {
            const distance=Math.abs(r.evidence[2][2][0]-r.evidence[1][2][0]);
            check(Number($("distance").value)===distance,"ruler reset");
            const old=$("facts").innerText;
            for (const d of [0,500,501,1000]) {
              $("distance").value=d;
              $("distance").dispatchEvent(new Event("input"));
              const x=Number($("virtual").getAttribute("cx"));
              check(x>10 && x<432,"ruler position");
              check($("facts").innerText===old && $("fact").textContent===answers[r.outcome],
                    "the simulation changed the record");
            }
            counts.position++;
          } else counts.other++;
          check(document.documentElement.scrollWidth<=innerWidth+1,"overflow");
        }
        return counts;
        }"""
    )
    assert result == {"position": 85, "other": 11}, result


def check_macro_report(browser) -> None:
    """The public aggregate page works on disk without scripts or a network."""
    report = (ROOT / "exercises/carry-macro.html").as_uri()
    for width, height in ((1440, 960), (1280, 900), (768, 1024), (390, 844), (320, 740)):
        context = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=width <= 768,
            has_touch=width <= 768,
        )
        page = context.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
        page.on("request", lambda request, requests=requests: requests.append(request.url))
        page.goto(report)
        expect(page.locator("script, #support, #lane, #farm")).to_have_count(0)
        for key, counts in (
            ("horizon", ("925", "930", "927")),
            ("distance", ("316", "152", "164")),
            ("choice-path", ("还能赶到吗", "营地真有野吗", "能赶上队友吗")),
            ("span", ("362,768", "326,887", "303,036")),
        ):
            group = page.locator(f"fieldset:has(input[name={key}])")
            view = group.locator(".pane:visible")
            for index, count in enumerate(counts):
                target = group.locator("label").nth(index)
                target.tap() if width <= 768 else target.click()
                expect(view).to_have_count(1)
                expect(view).to_contain_text(count)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            group.locator("input").last.focus()
            page.keyboard.press("ArrowRight")
            expect(group.locator("input").first).to_be_checked()
        for summary in page.locator("summary").all():
            summary.click()
        expect(page.locator("details[open]")).to_have_count(2)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert requests == [report] and not errors, (width, requests, errors)
        context.close()


def check_journey_report(browser) -> None:
    """Exercise only the published fictional route, even on a machine with local files."""
    report = (ROOT / "exercises/carry-journey.html").as_uri()
    for width, height in (
        (1440, 960),
        (1280, 900),
        (768, 1024),
        (760, 900),
        (390, 844),
        (320, 740),
    ):
        context = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=width <= 768,
            has_touch=width <= 768,
        )
        page = context.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda error, errs=errors: errs.append(str(error)))
        page.on("request", lambda request, urls=requests: urls.append(request.url))
        page.goto(report)
        page.set_default_timeout(3000)

        def choose(title, p=page, mobile=width <= 768):
            control = p.get_by_role("button", name=title, exact=True)
            control.tap() if mobile else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        expect(page.locator(".kicker")).to_contain_text("独立构造练习")
        expect(page.locator("#outcome")).to_be_hidden()
        choose("转野")
        expect(page.locator(".practice p")).to_contain_text("野怪")
        choose("下一步")
        expect(page.locator("#outcome")).to_be_hidden()
        expect(page.locator("#stepTitle")).to_be_focused()
        choose("查看实际走向与依据")
        expect(page.locator("#outcome")).to_contain_text("收线后转野")
        choose("全程路线")
        expect(page.locator(".entry")).to_have_count(31)
        page.locator(".chapter").last.click()
        assert 0 < page.locator(".entry").count() < 31
        page.get_by_label("按活动筛选").select_option(label="泉水与重生")
        expect(page.locator(".entry")).to_have_count(2)
        choose("回补")
        expect(page.locator("#outcome")).to_contain_text("生命净变 +77%")
        choose("支援机会")
        expect(page.locator(".signal")).to_have_count(3)
        page.locator(".signal summary").first.click()
        expect(page.locator(".signal .board")).to_have_count(3)
        choose("回到第 5 段")
        expect(page.locator("#outcome")).to_contain_text("共同在场期间打到原对手")
        choose("收入核对")
        page.locator("#content summary").click()
        expect(page.locator("#content table").first.locator("tbody tr")).to_have_count(29)
        expect(page.locator("#content table").last.locator("tbody tr")).to_have_count(30)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        choose("乙方")
        expect(page.locator("#content")).to_contain_text("未到 25")
        expect(page.locator("#sections")).to_be_hidden()
        page.get_by_role("button", name="甲方").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#outcome")).to_be_hidden()
        page.locator("#method summary").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert requests == [report] and not errors, (width, requests, errors)
        context.close()


def check_response_report(browser) -> None:
    """No verdict, future payment or pursuit table before the explicit reveal."""
    report = (ROOT / "exercises/carry-response.html").as_uri()
    for width, height in (
        (1440, 960),
        (1024, 768),
        (768, 1024),
        (560, 800),
        (390, 844),
        (320, 740),
    ):
        mobile = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=mobile,
            has_touch=mobile,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.on("request", lambda r, requests=requests: requests.append(r.url))
        page.set_default_timeout(3000)
        page.goto(report)

        def choose(title, p=page, touch=mobile):
            button = p.get_by_role("button", name=title, exact=True)
            button.tap() if touch else button.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        expect(page.locator(".label")).to_contain_text("独立构造练习")
        expect(page.locator(".result,.advisor")).to_have_count(0)
        assert "金。" not in page.locator("#desk").inner_text()
        assert (
            page.locator(".comparison button").first.evaluate(
                "b=>getComputedStyle(b).backgroundColor===getComputedStyle(b.closest('.group')).backgroundColor"
            )
            is False
        )
        choose("再等 4 秒")
        expect(page.locator(".choice-result")).to_contain_text("11:44")
        choose("短收再走")
        expect(page.locator(".advisor")).to_contain_text("可短收")
        choose("看途中变化 →")
        expect(page.locator("#stage")).to_be_focused()
        expect(page.locator(".result,.trace,.pursuit")).to_have_count(0)
        choose("揭晓实际走向 →")
        expect(page.locator(".verdict")).to_contain_text("短收有依据")
        expect(page.locator(".pursuit tbody tr")).to_have_count(4)
        expect(page.locator(".trace")).to_contain_text("11:45")
        choose("下一处 →")
        expect(page.locator(".result,.advisor")).to_have_count(0)
        expect(page.locator(".trip")).to_contain_text("传塔")
        choose("直接复盘")
        expect(page.locator(".verdict")).to_contain_text("及时接应")
        choose("下一处 →")
        choose("直接复盘")
        expect(page.locator(".verdict")).to_contain_text("复查停留")
        choose("下一处 →")
        choose("看途中变化 →")
        expect(page.locator("#stage")).to_contain_text("16:04")
        choose("先看情况")
        choose("揭晓实际走向 →")
        expect(page.locator(".decisions .advisor")).to_have_count(2)
        choose("下一处 →")
        choose("直接复盘")
        expect(page.locator(".facts")).to_contain_text("改为")
        choose("重新判断")
        page.locator("#filter").select_option("lane")
        expect(page.locator("#picker option")).to_have_count(4)
        choose("乙方")
        expect(page.locator("#desk")).to_contain_text("身份未定")
        choose("甲方")
        if mobile:
            page.locator("#picker").select_option("3")
        else:
            page.locator(".stamp").nth(3).press("Enter")
        expect(page.locator("#stage")).to_contain_text("16:00")
        page.get_by_role("button", name="现在支援", exact=True).press("Space")
        expect(page.locator(".advisor")).to_contain_text("目标要取舍")
        expect(page.locator(".facts")).to_have_count(0)
        assert not errors and requests == [report], (errors, requests)
        ctx.close()


def check_exit_report(browser) -> None:
    """Never disclose a future event before reveal. A different pause gets a new decision."""
    report = (ROOT / "exercises/carry-exit.html").as_uri()
    for width, height in (
        (1440, 960),
        (1024, 768),
        (768, 1024),
        (560, 800),
        (390, 844),
        (320, 740),
    ):
        small = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=small,
            has_touch=small,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda exc, seen=errors: seen.append(str(exc)))
        page.on("request", lambda req, seen=requests: seen.append(req.url))
        page.goto(report)

        def click(selector, p=page, touch=small):
            control = p.locator(selector)
            control.tap() if touch else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        expect(page.locator(".seal")).to_contain_text("独立构造练习")
        expect(page.locator("#cases option")).to_have_count(9)
        expect(page.locator("#stage")).to_contain_text("11:00")
        expect(page.locator("#outcome")).to_be_hidden()
        expect(page.locator(".column,#packets .record,#decision h4")).to_have_count(0)
        assert "11:15" not in page.locator("#desk").inner_text()
        page.locator("[data-choice=cover]").press("Space")
        expect(page.locator("#decision")).to_contain_text("建议掩护撤退")
        click("#forward")
        expect(page.locator("#clock")).to_have_text("11:01")
        expect(page.locator("#decision h4")).to_have_count(0)
        click("#reveal")
        expect(page.locator("#timeline-title")).to_be_focused()
        expect(page.locator("#clues")).to_contain_text("掩护迹象")
        expect(page.locator("#areas")).to_contain_text("连续发育证据")
        expect(page.locator("#strip .column")).to_have_count(60)
        click("#packet-book summary")
        expect(page.locator("#packets")).to_contain_text("野区 +24")
        click("#reset")
        expect(page.locator("#stage")).to_be_focused()
        expect(page.locator("#clock")).to_have_text("11:00")
        expect(page.locator(".column,#packets .record,#decision h4")).to_have_count(0)
        click("#next")
        click("[data-choice=chase]")
        expect(page.locator("#decision")).to_contain_text("建议继续追击")
        click("#reveal")
        expect(page.locator(".bout")).to_have_count(2)
        click("[data-gap='8']")
        expect(page.locator(".bout")).to_have_count(1)
        expect(page.locator(".bout")).to_contain_text("13:03")
        page.locator("#cursor").press("ArrowRight")
        expect(page.locator("#clock")).to_have_text("12:44")
        page.locator("#cases").select_option("860")
        expect(page.locator("#outcome")).to_be_hidden()
        click("#reveal")
        expect(page.locator("#compare")).to_contain_text("14:45 野区 +20")
        click("[data-gap='3']")
        expect(page.locator("#compare")).to_contain_text("14:26 兵线 +41")
        expect(page.locator("#clocks")).to_contain_text("其他正额 +65")
        click("#anchors button:has-text('打塔')")
        expect(page.locator("#now")).to_contain_text("本人打塔")
        page.locator("#cases").select_option("1160")
        expect(page.locator("#empty")).to_be_visible()
        expect(page.locator("#play")).to_be_hidden()
        click("#arrived")
        expect(page.locator("#cases option")).to_have_count(7)
        page.locator("#cases").select_option("1496")
        click("#reveal")
        expect(page.locator("#compare")).to_contain_text("暂离未确认")
        expect(page.locator(".column")).to_have_count(3)
        click("#b")
        expect(page.locator("#empty")).to_contain_text("身份未定")
        expect(page.locator(".column,#packets .record")).to_have_count(0)
        click("#a")
        page.goto(report + "#a-1060")
        expect(page.locator("#clock")).to_have_text("17:43")
        click("#reveal")
        expect(page.locator("#brief")).to_contain_text("停追")
        assert not errors and requests == [report], (errors, requests)
        ctx.close()


def check_routes_report(browser) -> None:
    """Change only the current assumptions. Revealing the same clip must not change its facts."""
    report = (ROOT / "exercises/carry-routes.html").as_uri()
    for width, height in (
        (1440, 960),
        (1024, 768),
        (768, 1024),
        (560, 800),
        (390, 844),
        (320, 740),
    ):
        small = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=small,
            has_touch=small,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, items=errors: items.append(str(e)))
        page.on("request", lambda req, items=requests: items.append(req.url))
        page.goto(report)

        def click(selector, p=page, touch=small):
            control = p.locator(selector)
            control.tap() if touch else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        expect(page.locator("#case option")).to_have_count(16)
        expect(page.locator("#cards .pick")).to_have_count(3)
        expect(page.locator("#stamp")).to_have_text("11:15")
        expect(page.locator("#answer")).to_be_hidden()
        expect(page.locator("#outcome")).to_be_hidden()
        expect(page.locator("#coverage")).to_be_hidden()
        expect(page.locator(".tower .meter .wait")).to_have_count(1)
        assert "11:27" not in page.locator("#lesson").inner_text()
        page.locator(".tower .pick").press("Space")
        expect(page.locator("#judgment")).to_be_focused()
        expect(page.locator("#verdict h3")).to_have_text("等兵推塔")
        expect(page.locator("#verdict .trial")).to_contain_text("会改选清线再走")
        click("[data-goal=farm]")
        expect(page.locator("#verdict h3")).to_have_text("清线再走")
        click("[data-goal=map]")
        page.locator("#budget").select_option("0")
        expect(page.locator("#verdict h3")).to_have_text("清线再走")
        expect(page.locator("#reasons")).to_contain_text("超出设定")
        page.locator("#budget").select_option("4")
        click("#detour summary")
        range_value(page, "#siege", 7)
        expect(page.locator("#onward")).to_contain_text("多 10.2 秒")
        click("#reveal")
        expect(page.locator("#after")).to_be_focused()
        expect(page.locator("#first")).to_contain_text("其他收入 +38")
        expect(page.locator("#proved")).to_contain_text("11:27")
        expect(page.locator("#forecasts")).to_contain_text("同一只兵")
        click("#ledger summary")
        expect(page.locator("#packets")).to_contain_text("野区 +36")
        range_value(page, "#time", 12)
        page.locator("#time").press("ArrowRight")
        expect(page.locator("#clock")).to_have_text("11:28")
        click("#retry")
        expect(page.locator("#stamp")).to_be_focused()
        expect(page.locator("#outcome")).to_be_hidden()
        expect(page.locator("#changes button,#legs button,#packets p")).to_have_count(0)
        click(".neutral .pick")
        click("#reveal")
        expect(page.locator("#first")).to_contain_text("11:29")
        expect(page.locator("#sum")).to_contain_text("野区 +63")
        click("#again")
        click("#next")
        click(".creep .pick")
        expect(page.locator("#verdict h3")).to_have_text("清线再走")
        click("#reveal")
        expect(page.locator("#legs")).to_contain_text("已移开超过")
        page.locator("#case").select_option("forks-a-1485")
        expect(page.locator("#verdict")).to_have_text("")
        expect(page.locator("#coverage")).to_be_hidden()
        click("#defer")
        expect(page.locator("#verdict h3")).to_have_text("直接转野换区")
        click("#reset")
        page.goto(report + "#forks-a-1125-1126")
        expect(page.locator("#stamp")).to_have_text("18:46")
        click(".tower .pick")
        expect(page.locator("#reasons")).to_contain_text("可见对手")
        click("#reveal")
        click("#changes .row:first-child button")
        expect(page.locator("#stamp")).to_have_text("18:45")
        expect(page.locator("#answer")).to_be_hidden()
        assert not errors and requests == [report], (errors, requests)
        ctx.close()


def check_relay_report(browser) -> None:
    """Try one more camp, make a handoff, lose it, and walk the same clock without a reveal."""
    report = (ROOT / "exercises/carry-relay.html").as_uri()
    for width, height in (
        (1440, 960),
        (1024, 768),
        (768, 1024),
        (560, 800),
        (390, 844),
        (320, 740),
    ):
        small = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=small,
            has_touch=small,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, items=errors: items.append(str(e)))
        page.on("request", lambda req, items=requests: items.append(req.url))
        page.goto(report)

        def click(selector, p=page, touch=small):
            control = p.locator(selector)
            control.tap() if touch else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        expect(page.locator("#lesson option")).to_have_count(24)
        expect(page.locator("#stamp")).to_have_text("11:00")
        expect(page.locator("#answer")).to_be_hidden()
        expect(page.locator("#reveal")).to_be_hidden()
        expect(page.locator("#coverage")).to_be_hidden()
        expect(page.locator(".route .deadline")).to_have_count(3)
        expect(page.locator(".camp .stat strong")).to_have_text("20 秒")
        expect(page.locator("#eta")).to_contain_text("22 秒")
        assert "11:22" not in page.locator("#desk").inner_text()
        click("#team summary")
        expect(page.locator(".mate")).to_have_count(4)
        page.locator(".camp .pick").press("Space")
        expect(page.locator("#verdict")).to_be_focused()
        expect(page.locator("#call")).to_have_text("多打一组再回线")
        expect(page.locator("#threshold")).to_contain_text("最迟 11:08")
        page.locator("#dwell").press("ArrowRight")
        expect(page.locator("#value")).to_have_text("6 秒")
        expect(page.locator("#call")).to_have_text("自己接线")
        click("#defaults")
        click("#longer")
        expect(page.locator("#call")).to_have_text("自己接线")
        expect(page.locator("#threshold")).to_contain_text("少于 2.8 秒")
        click("#open")
        expect(page.locator("#after")).to_be_focused()
        expect(page.locator("#first")).to_contain_text("其他收入 +17")
        expect(page.locator("#earned")).to_contain_text("野区 +26、野区 +15")
        expect(page.locator("#window-note")).to_contain_text("3 秒后")
        expect(page.locator("#entries")).to_contain_text("11:22")
        click("#ledger summary")
        expect(page.locator("#packets")).to_contain_text("兵线 +43")
        range_value(page, "#time", 5)
        page.locator("#time").press("ArrowRight")
        expect(page.locator("#clock")).to_have_text("11:06")
        click("#retry")
        expect(page.locator("#stamp")).to_have_text("11:06")
        expect(page.locator("#answer")).to_be_hidden()
        expect(page.locator("#longer")).not_to_be_checked()
        expect(page.locator("#call,#earned,#course,#scope,#window-note")).to_have_text([""] * 5)
        click(".back .pick")
        click("#open")
        expect(page.locator("#earned")).to_contain_text("兵线 +43")
        expect(page.locator("#total")).to_have_text("野区 +72 · 兵线 +77")
        click("#again")
        click("#related button:first-child")
        expect(page.locator("#eta")).to_contain_text("16 秒")
        click(".camp .pick")
        expect(page.locator("#call")).to_have_text("自己接线")
        click("#next")
        click(".split .pick")
        expect(page.locator("#call")).to_have_text("队友接线，自己留在对侧")
        expect(page.locator("#fallback")).to_contain_text("建议自己接线")
        click("#open")
        expect(page.locator("#handoff")).to_contain_text("13:16")
        expect(page.locator("#total")).to_have_text("野区 +57 · 兵线 +0")
        click("#next")
        click("#later")
        expect(page.locator("#stamp")).to_have_text("14:01")
        expect(page.locator("#nearest")).to_contain_text("正在远离")
        expect(page.locator("#changes button,#actions button")).to_have_count(0)
        click(".split .pick")
        expect(page.locator("#call")).to_have_text("自己接线")
        expect(page.locator("#threshold")).to_contain_text("余 0.9 秒")
        click("#earlier")
        click("#defer")
        click("#open")
        expect(page.locator("#window-note")).to_contain_text("14:01")
        click("#changes .event:nth-child(2) button")
        expect(page.locator("#stamp")).to_have_text("14:01")
        expect(page.locator("#reveal")).to_be_hidden()
        page.locator("#lesson").select_option("exercise-a-900")
        click(".split .pick")
        click("#strict")
        expect(page.locator("#call")).to_have_text("多打一组再回线")
        click("#reset")
        page.goto(report + "#exercise-a-960-969")
        expect(page.locator("#stamp")).to_have_text("16:09")
        click("#defer")
        expect(page.locator("#why")).to_contain_text("落后前兵")
        click("#open")
        expect(page.locator("#entries")).to_contain_text("净掉 9 个百分点")
        page.locator("#lesson").select_option("prior-a-688")
        expect(page.locator("#eta")).to_contain_text("未知")
        click("#defer")
        expect(page.locator("#call")).to_have_text("先确认分工与资源")
        assert not errors and requests == [report], (errors, requests)
        ctx.close()


def check_defense_report(browser) -> None:
    """Audit the blind cursor, alternative towers and receipts on desktop and touch."""
    report = (ROOT / "exercises/carry-defense.html").as_uri()
    for width, height in (
        (1440, 960),
        (1024, 768),
        (768, 1024),
        (560, 800),
        (390, 844),
        (320, 740),
    ):
        small = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            offline=True,
            is_mobile=small,
            has_touch=small,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, items=errors: items.append(str(e)))
        page.on("request", lambda req, items=requests: items.append(req.url))
        page.goto(report)

        def click(selector, p=page, touch=small):
            control = p.locator(selector)
            control.tap() if touch else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        def choose(t, p=page):
            p.select_option("#lesson", f"exercise-a-{t}")
            expect(p.locator("#actual")).to_be_hidden()
            expect(p.locator("#analysis")).to_be_hidden()
            expect(p.locator("#outcome")).to_be_empty()
            expect(p.locator("#scope")).to_be_empty()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        expect(page.locator("#lesson option")).to_have_count(14)
        expect(page.locator("#stamp")).to_have_text("11:00")
        expect(page.locator("#analysis")).to_be_hidden()
        expect(page.locator("#coverage")).to_be_hidden()
        expect(page.locator("#actual")).to_be_hidden()
        expect(page.locator("#stats")).to_contain_text("预计晚 3.4 秒")
        click("#before summary")
        expect(page.locator("#history")).to_contain_text("队友接战")
        click("#evidence summary")
        expect(page.locator("#details .track")).to_have_count(2)
        expect(page.locator("#details")).to_contain_text("脚程 0 秒")
        click("[data-pick=tp]")
        expect(page.locator("#verdict h3")).to_have_text("交 TP 补位 · 塔 1")
        expect(page.locator("#budget")).to_contain_text("余 3.5 秒")
        click("#flips button:first-of-type")
        expect(page.locator("#verdict h3")).to_have_text("先叫人协防")
        click("#reset")
        expect(page.locator("#verdict h3")).to_contain_text("交 TP")
        expect(page.locator("#outcome")).to_be_empty()
        click("#reveal")
        expect(page.locator("#outcome")).to_contain_text("兵线 +43、兵线 +32")
        expect(page.locator("#outcome")).to_contain_text("实际用时 7 秒")
        click("#coverage summary")
        expect(page.locator("#scope")).to_contain_text("上轮分线练习")
        click("#again")
        expect(page.locator("#changes")).to_be_empty()
        expect(page.locator("#coverage")).to_be_hidden()
        click("#forward")
        expect(page.locator("#stamp")).to_have_text("11:01")
        expect(page.locator("#analysis")).to_be_hidden()
        click("#wait")
        expect(page.locator("#verdict")).to_contain_text("去向还未核清")
        click("#reveal")
        click("#back")
        expect(page.locator("#stamp")).to_have_text("11:00")
        click("[data-pick=cover]")
        click("#pairs button:first-of-type")
        expect(page.locator("#stamp")).to_have_text("12:00")
        click("[data-pick=cover]")
        expect(page.locator("#verdict")).to_contain_text("队友 2")
        expect(page.locator("#verdict")).to_contain_text("等候的上限")
        page.select_option("#cover", "none")
        expect(page.locator("#verdict h3")).to_contain_text("交 TP")
        click("#reveal")
        expect(page.locator("#outcome")).to_contain_text("12:10")
        choose(780)
        click("[data-pick=trade]")
        expect(page.locator("#verdict h3")).to_contain_text("压塔")
        click("#pairs button")
        expect(page.locator("#stamp")).to_have_text("23:00")
        click("[data-pick=trade]")
        expect(page.locator("#verdict h3")).to_contain_text("交 TP")
        choose(840)
        click("[data-pick=farm]")
        expect(page.locator("#verdict")).to_contain_text("先收当前资源")
        choose(900)
        click("[data-pick=tp]")
        expect(page.locator("#budget .risky")).to_contain_text("塔 1 待核")
        expect(page.locator("#verdict h3")).to_contain_text("塔 2")
        page.select_option("#detour", "1")
        expect(page.locator("#budget")).to_contain_text("8.3 秒")
        choose(1020)
        click("[data-pick=tp]")
        expect(page.locator("#verdict h3")).to_contain_text("协防")
        page.select_option("#channel", "3")
        expect(page.locator("#verdict h3")).to_contain_text("交 TP")
        choose(1140)
        click("[data-pick=tp]")
        click("#reveal")
        expect(page.locator("#outcome")).to_contain_text("无法区分取消")
        choose(1200)
        click("[data-pick=cover]")
        page.select_option("#cover", "present")
        expect(page.locator("#verdict h3")).to_contain_text("交 TP")
        choose(1320)
        click("[data-pick=tp]")
        expect(page.locator("#verdict")).to_contain_text("立即减压")
        choose(1441)
        click("#forward")
        page.reload()
        expect(page.locator("#stamp")).to_have_text("24:02")
        expect(page.locator("#verdict")).to_be_empty()
        click("#restart")
        expect(page.locator("#stamp")).to_have_text("24:01")
        click("#next")
        expect(page.locator("#stamp")).to_have_text("11:00")
        assert not errors and [url.split("#")[0] for url in requests] == [report, report]
        ctx.close()


def check_pace_report(browser) -> None:
    """Follow the same seconds across touch, keyboard, income clocks and blind links."""
    report = (ROOT / "exercises/carry-pace.html").as_uri()
    for width in (1440, 1024, 768, 560, 390, 320):
        mobile = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": 840},
            is_mobile=mobile,
            has_touch=mobile,
            offline=True,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, items=errors: items.append(str(e)))
        page.on("request", lambda req, items=requests: items.append(req.url.split("#")[0]))

        def click(selector, p=page, touch=mobile):
            control = p.locator(selector)
            control.tap() if touch else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.goto(report + "#exercise-a-660-pause")
        expect(page.locator("#blindTime")).to_contain_text("11:00")
        expect(page.locator("#scene")).to_contain_text("步行约 13.4 秒")
        expect(page.locator("#role")).to_be_hidden()
        expect(page.locator("#desk")).to_be_hidden()
        expect(page.locator("#advice")).to_be_empty()
        assert all(
            s not in page.locator("body").inner_text()
            for s in ("1667", "兵线 +43", "交 TP 补位", "相符落地", "15:00 正补", "11:10")
        )
        click('[data-vote="交 TP 回防"]')
        expect(page.locator("#advice strong").first).to_have_text("交 TP 补位")
        expect(page.locator("#advice")).to_contain_text("3.5 秒")
        assert "+32" not in page.locator("body").inner_text()
        click("#reveal")
        expect(page.locator("#stats")).to_contain_text("1667 金")
        expect(page.locator("#overview svg")).to_have_count(3)
        expect(page.locator("#source option")).to_have_count(4)
        expect(page.locator("#interval option")).to_have_count(53)
        expect(page.locator("#parts")).to_contain_text("有任务证据 7 秒")
        expect(page.locator("#picks article")).to_have_count(3)
        expect(page.locator("#cursor")).to_have_attribute("min", "659")
        expect(page.locator("#cursor")).to_have_attribute("max", "670")
        page.locator("#cursor").press("ArrowRight")
        expect(page.locator("#now")).to_contain_text("11:01")
        click("#back")
        click("#all")
        expect(page.locator("#now")).to_contain_text("11:00")
        expect(page.locator("#stats")).to_contain_text("1747 金")
        expect(page.locator("#interval option")).to_have_count(55)
        expect(page.locator("#edges")).to_contain_text("其他 +18")
        click("#farm")
        click("#receipts summary")
        expect(page.locator("#book")).to_contain_text("兵线 +43")
        expect(page.locator("#book")).to_contain_text("兵线 +32")
        expect(page.locator("#book")).to_contain_text("其他 +18")
        range_value(page, "#cursor", 665)
        expect(page.locator("#moment")).to_contain_text("跳变与传塔相符")
        click("#moments summary")
        expect(page.locator("#trace .stamp")).to_have_count(12)
        click("#trail summary")
        page.select_option("#topic", "defense")
        expect(page.locator("#milestones")).to_contain_text("原接线条件失效")
        click("#milestones .stamp:first-child button")
        expect(page.locator("#now")).to_contain_text("11:00")
        page.select_option("#topic", "money")
        expect(page.locator("#milestones .stamp")).to_have_count(53)
        click("#trail summary")
        click("#jump button:text-is('等长对照')")
        expect(page.locator("#duel .short")).to_have_count(2)
        expect(page.locator("#duel .short").first).to_contain_text("本人交战 5 秒")
        expect(page.locator("#duel .short").last).to_contain_text("兵旁出手 20 秒")
        click("#duel button")
        expect(page.locator("#fromto")).to_contain_text("14:40")
        click("#restart summary")
        expect(page.locator("#recheck button")).to_have_count(1)
        click("#recheck button")
        expect(page.locator("#now")).to_contain_text("10:49")
        expect(page.locator("#readout")).to_contain_text("同一只敌兵")
        click("#picks .longest")
        expect(page.locator("#fromto")).to_contain_text("47 秒")
        expect(page.locator("#diagnosis")).to_have_text("全程无法接通")
        page.select_option("#interval", "9")
        expect(page.locator("#diagnosis")).to_have_text("同秒分批")
        expect(page.locator("#cursor")).to_be_disabled()
        expect(page.locator("#detail")).to_contain_text("没有可分配")
        page.reload()
        expect(page.locator("#interval")).to_have_value("9")
        click("#next")
        expect(page.locator("#parts")).to_contain_text("至收款 2 秒")
        page.select_option("#source", "1")
        expect(page.locator("#empty")).to_be_visible()
        expect(page.locator("#desk")).to_be_hidden()
        page.select_option("#source", "2")
        expect(page.locator("#audit")).to_contain_text("回防比较 14 次")
        expect(page.locator("#interval option")).to_have_count(25)
        page.select_option("#source", "0")
        click("#practice")
        expect(page.locator("#advice")).to_be_empty()
        expect(page.locator("#scene")).to_contain_text("队友生命")
        expect(page.locator("#desk")).to_be_hidden()
        assert not errors and requests == [report, report]
        ctx.close()


def check_recovery_report(browser) -> None:
    """Frozen post-fight choice, alternate paths, actual movement and prior pace links."""
    report = (ROOT / "exercises/carry-recovery.html").as_uri()
    pace = (ROOT / "exercises/carry-pace.html").as_uri()
    for width in (1440, 1024, 768, 560, 390, 320):
        mobile = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": 840},
            is_mobile=mobile,
            has_touch=mobile,
            offline=True,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, items=errors: items.append(str(e)))
        page.on("request", lambda r, items=requests: items.append(r.url.split("#")[0]))

        def click(selector, p=page, touch=mobile):
            control = p.locator(selector)
            control.tap() if touch else control.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.goto(report)
        expect(page.locator("#time")).to_contain_text("14:36")
        expect(page.locator("#wave")).to_contain_text("刚好赶上")
        expect(page.locator("#facts")).to_contain_text("本人近期打过塔")
        expect(page.locator("#navigator")).to_be_hidden()
        expect(page.locator("#reveal")).to_be_hidden()
        expect(page.locator("#advice")).to_be_empty()
        assert not any(word in page.inner_text("body") for word in ("14:41", "+41", "正补领先"))
        click("[data-vote=tower]")
        expect(page.locator("#advice h2")).to_contain_text("跟兵压塔")
        click("[data-path=detour]")
        expect(page.locator("#advice h2")).to_contain_text("回去收线")
        expect(page.locator("#wave")).to_contain_text("晚到 0.4 秒")
        click("[data-time='4']")
        expect(page.locator("#wave")).to_contain_text("晚到 2.4 秒")
        click("[data-time='0']")
        expect(page.locator("#wave")).to_contain_text("还余 1.6 秒")
        click("#restart")
        expect(page.locator("#advice")).to_be_empty()
        click("[data-vote=creep]")
        click("#show")
        expect(page.locator("#result")).to_contain_text("14:41")
        expect(page.locator("#tracking")).to_contain_text("14:40 看到同一只兵")
        expect(page.locator("#turns")).to_contain_text("14:37")
        expect(page.locator("#turns")).to_contain_text("这波兵已在己塔附近")
        click("#turns button:has-text('14:37')")
        expect(page.locator("#time")).to_contain_text("14:37")
        expect(page.locator("#advice")).to_contain_text("再留这段时间")
        click("#back")
        expect(page.locator("#actual")).to_contain_text("打塔")
        expect(page.locator("#seek a")).to_have_count(0)
        result = page.inner_text("#result")
        click("[data-path=detour]")
        assert page.inner_text("#result") == result
        page.locator("#cursor").press("ArrowRight")
        expect(page.locator("#time")).to_contain_text("14:37")
        click("#back")
        click("#forward")
        expect(page.locator("#strip [aria-current=true]")).to_have_attribute("data-index", "6")
        click("#strip button.hit")
        expect(page.locator("#time")).to_contain_text("14:41")
        expect(page.locator("#forward")).to_be_disabled()
        click("#again")
        expect(page.locator("#reveal")).to_be_hidden()
        expect(page.locator("#advice")).to_be_empty()
        assert page.url.endswith("#exercise-a-870-881-pause")
        page.reload()
        expect(page.locator("#time")).to_contain_text("14:41")
        expect(page.locator("#role")).to_be_hidden()
        click("#replay")
        click("#shortlist button:first-child")
        expect(page.locator("#time")).to_contain_text("10:36")
        expect(page.locator("#strip button.review")).to_have_count(5)
        expect(page.locator("#diagnosis")).to_contain_text("连续 5 秒")
        click("#ledger summary")
        expect(page.locator("#cash")).to_contain_text("10:42 第 1 批")
        click("#next")
        expect(page.locator("#result")).to_contain_text("没有能接到这一下的实收")
        click("#next")
        range_value(page, "#cursor", 5)
        expect(page.locator("#advice h2")).to_contain_text("掩护队友")
        expect(page.locator("#facts")).to_contain_text("相距 1600")
        click("#prev")
        expect(page.locator("#origin")).to_contain_text("11:30")
        page.select_option("#team", "exercise-b")
        expect(page.locator("#study")).to_be_hidden()
        expect(page.locator("#role")).to_contain_text("身份未定")
        page.select_option("#team", "prior-a")
        click("#record summary")
        expect(page.locator("#rows button")).to_have_count(8)
        click("#rows button:nth-child(7)")
        expect(page.locator("#time")).to_contain_text("10:51")
        expect(page.locator("#diagnosis")).to_contain_text("圈出了 3 秒")
        expect(page.locator("#actual")).to_contain_text("367")
        expect(page.locator("#shortlist button")).to_have_count(0)
        page.select_option("#case", "7")
        expect(page.locator("#status")).to_have_text("本人死亡")
        expect(page.locator("#study")).to_be_hidden()
        expect(page.locator("#timeline")).to_be_hidden()
        page.select_option("#case", "0")
        target = page.locator("#seek a")
        target.tap() if mobile else target.click()
        page.wait_for_url(pace + "#exercise-a-649*")
        expect(page.locator("#now")).to_contain_text("10:49")
        assert not errors and requests == [report, report, pace]
        ctx.close()


def check_focus_report(browser) -> None:
    """Only the two public exercises. Test both blind and retrospective entry points."""
    report = (ROOT / "exercises/carry-focus.html").as_uri()
    pace = (ROOT / "exercises/carry-pace.html").as_uri()
    recovery = (ROOT / "exercises/carry-recovery.html").as_uri()
    for width in (1440, 1024, 768, 560, 390, 320):
        mobile = width <= 768
        ctx = browser.new_context(
            viewport={"width": width, "height": 840},
            is_mobile=mobile,
            has_touch=mobile,
            offline=True,
        )
        page = ctx.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e, items=errors: items.append(str(e)))
        page.on("request", lambda r, items=requests: items.append(r.url.split("#")[0]))

        def click(selector, p=page, touch=mobile):
            item = p.locator(selector)
            item.tap() if touch else item.click()
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.goto(report)
        expect(page.locator("#time")).to_have_text("10:42")
        expect(page.locator("#menu button")).to_have_count(3)
        expect(page.locator("#role")).to_be_empty()
        expect(page.locator("#call")).to_be_empty()
        expect(page.locator("#summary")).to_be_empty()
        click("#menu button:nth-child(2)")
        expect(page.locator("#time")).to_have_text("11:00")
        click("#options button:last-child")
        expect(page.locator("#call")).to_contain_text("TP")
        expect(page.locator("#comparison")).to_be_focused()
        expect(page.locator("#outcome")).to_be_hidden()
        expect(page.locator("#money")).to_be_empty()
        click("#show")
        expect(page.locator("#actual")).to_be_focused()
        expect(page.locator("#money")).to_contain_text("11:02")
        expect(page.locator("#money")).to_contain_text("+32")
        expect(page.locator("#summary")).to_contain_text("+75")
        click('#route button[data-time="665"]')
        expect(page.locator("#now")).to_have_text("11:05")
        click("#back")
        expect(page.locator("#now")).to_have_text("11:04")
        page.locator("#cursor").press("End")
        expect(page.locator("#forward")).to_be_disabled()
        page.reload()
        expect(page.locator("#actual")).to_be_visible()
        expect(page.locator("#chosen")).not_to_contain_text("你的选择")
        click("#again")
        expect(page.locator("#call")).to_be_empty()
        expect(page.locator("#summary")).to_be_empty()
        click("#all")
        expect(page.locator("#picks article")).to_have_count(3)
        expect(page.locator("#picks article:first-child")).to_contain_text("11:00")
        page.locator("#scrub").press("Home")
        expect(page.locator("#earlier")).to_be_disabled()
        page.locator("#scrub").press("End")
        expect(page.locator("#later")).to_be_disabled()
        range_value(page, "#scrub", 670)
        expect(page.locator("#wallet")).to_contain_text("+75")
        click("#earlier")
        expect(page.locator("#sample")).to_contain_text("11:09")
        click("#later")
        click("#coverage summary")
        expect(page.locator("#contacts a")).to_have_count(8)
        click("#picks article:first-child button:last-child")
        expect(page.locator("#wallet")).to_be_empty()
        expect(page.locator("#picks")).to_be_empty()
        page.select_option("#team", "pace-b")
        expect(page.locator("#empty")).to_be_visible()
        expect(page.locator("#menu")).to_be_empty()
        page.select_option("#team", "recovery-a")
        click("#menu button:last-child")
        expect(page.locator("#time")).to_have_text("14:36")
        click("#options button:first-child")
        expect(page.locator("#trials")).to_contain_text("刚好赶上")
        expect(page.locator("#trials")).to_contain_text("预计晚 0.4 秒")
        expect(page.locator("#notes")).to_be_empty()
        click("#show")
        expect(page.locator("#notes")).to_contain_text("14:37")
        expect(page.locator("#links a")).to_have_count(1)
        link = page.locator("#links a")
        link.tap() if mobile else link.click()
        page.wait_for_url(recovery + "#exercise-a-870-876*")
        expect(page.locator("#time")).to_contain_text("14:36")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.goto(report + "#pace-a-all")
        range_value(page, "#scrub", 642)
        target = page.locator("#deep a")
        target.tap() if mobile else target.click()
        page.wait_for_url(pace + "#exercise-a-642*")
        expect(page.locator("#now")).to_contain_text("10:42")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors and requests == [report, report, recovery, report, pace]
        ctx.close()


def main() -> None:
    (ROOT / "output").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "output", prefix="browser-") as folder:
        output = Path(folder) / "index.html"
        practice = Path(folder) / "practice.md"
        # An isolated pending-task fixture keeps actual learning progress out of UI tests.
        text = (ROOT / "docs" / "roadmap.md").read_text(encoding="utf-8")
        practice.write_text(
            re.sub(r"(\| L\d{2} / )[^|]+(?=\|)", r"\1待做 ", text), encoding="utf-8"
        )
        subprocess.run(
            [
                sys.executable,
                "-I",
                str(ROOT / "build.py"),
                "--learning-roadmap",
                str(practice),
                "--output",
                str(output),
            ],
            check=True,
            capture_output=True,
        )
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            check_page(context.new_page(), output)
            context.close()
            check_wave_lesson(browser)
            check_macro_report(browser)
            check_journey_report(browser)
            check_response_report(browser)
            check_exit_report(browser)
            check_routes_report(browser)
            check_relay_report(browser)
            check_defense_report(browser)
            check_pace_report(browser)
            check_recovery_report(browser)
            check_focus_report(browser)
            browser.close()
    print(
        "Browser checks passed for lessons, waves, macro, journey, support, exit, "
        "routes, relay, defense, pace, recovery and focus."
    )


if __name__ == "__main__":
    main()
