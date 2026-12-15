from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from akg.knowledge import digest
from verification.graph_scale import examples
from workbench.drafts import Drafts
from workbench.explore import GraphReader, Projection
from workbench.graph import build_graph, sample_document


class ExploreTests(TestCase):
    def test_distillation_scope_and_bounded_unselected_list(self):
        graph = build_graph([])
        empty = Projection(graph).view(mode="operators")
        self.assertEqual((empty["static_calls"],empty["contracts"]),(1,1))
        self.assertEqual(empty["operators"],0)
        self.assertEqual(empty["releases"]["items"],[])
        self.assertFalse(empty["executable"] or empty["published"])
        sample = next(n for n in graph["nodes"] if n["kind"]=="unit")
        for index in range(16):
            unit = deepcopy(sample)
            unit.update(id=f"unit:{index}",draft=str(index),scope="draft",derived=dict(
                entry=f"synthetic.Public.read{index}:()I",candidate=index,
                operator_review=dict(reason="aggregation", executable=False)))
            graph["nodes"].append(unit)
        view = Projection(graph,"draft")
        summary = view.view()["distillation"]
        self.assertEqual(summary["reviewed_units"],16)
        self.assertNotIn("deferred",summary)
        first = view.view(mode="operators")["deferred"]
        last = view.view(mode="operators",unit_page=4)["deferred"]
        self.assertEqual((first["pages"],len(first["items"]),len(last["items"])),(2,12,4))
        self.assertEqual(len({row["draft"] for row in first["items"] + last["items"]}),16)
        self.assertEqual(Projection(graph,"knowledge").view(mode="operators")["reviewed_units"],0)

    def test_read_only_cache_and_updates_without_a_draft_change(self):
        with TemporaryDirectory() as directory:
            store = Drafts(Path(directory))
            reader = GraphReader(store)
            view = {"mode":"operators"}
            reader.read(view)
            ms = store.path.stat().st_mtime_ns
            graph = reader.graph
            self.assertEqual(reader.read(view)["operators"],0)
            self.assertIs(reader.graph,graph)
            self.assertEqual(store.path.stat().st_mtime_ns,ms)
            for mode in ("delete", "wal"):
                with closing(store.connect()) as db:
                    self.assertEqual(db.execute("PRAGMA journal_mode="+mode).fetchone()[0],mode)
                    db.execute("CREATE TABLE IF NOT EXISTS aux_evidence (label TEXT)")
                    db.commit()
                    reader.read(view)
                    graph = reader.graph
                    db.execute("INSERT INTO aux_evidence VALUES (?)",(mode,))
                    db.commit()
                    reader.read(view)
                    self.assertIsNot(reader.graph,graph)
                    graph = reader.graph
                    reader.read(view)
                    self.assertIs(reader.graph,graph)

    def test_overview_and_bounded_projection(self):
        small = Projection(build_graph([]))
        self.assertEqual(small.view()["mode"], "overview")
        lab = small.view(mode="focus")
        self.assertEqual({n["kind"] for n in lab["nodes"]}, {"unit", "model", "tool"})
        self.assertEqual(small.view(query="SECTION_B")["center"]["label"], "断面")
        self.assertEqual(small.view(query="nothing")["nodes"], [])
        graph = build_graph(examples(13))
        index = Projection(graph)
        self.assertFalse(index.small)
        shared = next(n["id"] for n in graph["nodes"] if n["label"] == "fixture.Shared")
        ids = []
        for i in range(3):
            view = index.view(focus=shared, mode="overview", left=i)
            self.assertEqual(view["mode"], "focus")
            self.assertLessEqual(len(view["nodes"]), 7)
            self.assertEqual(view["left"]["total"], 13)
            self.assertEqual(len(view["edges"]), 2 * len(view["left"]["items"]))
            ids.extend(view["left"]["items"])
        self.assertEqual(len(set(ids)), 13)
        self.assertEqual(len(ids), 13)
        self.assertEqual(index.view(query="DEMO-00013")["center"]["id"], ids[-1])
        self.assertEqual(index.view(kind="unit", results=1)["matches"]["total"], 15)

    def test_role_and_scope_are_applied_before_paging(self):
        graph = build_graph(examples(13))
        index = Projection(graph)
        shared = next(n["id"] for n in graph["nodes"] if n["label"] == "fixture.Shared")
        inputs = index.view(focus=shared, column="status", role="input")
        outputs = index.view(focus=shared, column="status", role="output")
        self.assertEqual(inputs["left"]["total"], 7)
        self.assertEqual(outputs["left"]["total"], 6)
        self.assertTrue(
            set(inputs["left"]["items"]).isdisjoint(outputs["left"]["items"])
        )
        self.assertTrue(
            all(e["mapping"]["column"] == "status" for e in inputs["edges"])
        )
        self.assertEqual(index.view(focus=shared, column="unknown")["edges"], [])
        self.assertIsNone(
            Projection(graph, "fixture").view(query="DEMO-00013")["center"]
        )
        self.assertEqual(Projection(graph, "fixture").view()["total"], 4)
        self.assertEqual(
            Projection(graph, "knowledge").view()["counts"].get("jar", 0), 0
        )
        self.assertEqual(Projection(graph, "draft").view()["total"], 16)

    def test_graph_reader_refreshes_after_external_save(self):
        with TemporaryDirectory() as directory:
            reader = GraphReader(Drafts(Path(directory)))
            store = Drafts(Path(directory))
            self.assertEqual(reader.read({"scope": "draft"})["total"], 0)
            doc = sample_document()
            saved = store.save({"id": None, "revision": None, "document": doc})
            self.assertEqual(reader.read({"scope": "draft"})["total"], 4)
            doc["logic_ir"]["mappings"] = []
            store.save(
                {"id": saved["id"], "revision": saved["revision"], "document": doc}
            )
            self.assertEqual(reader.read({"scope": "draft"})["total"], 3)
            for bad in (
                {"scope": "*"},
                {"results": -1},
                {"column": None},
                {"mode": "execute"},
                {"group_by": "unknown"},
            ):
                with self.assertRaises(ValueError):
                    reader.read(bad)

    def test_cluster_outline_and_multi_hub_focus_projections(self):
        base = sample_document()
        base_tool = base["logic_ir"]["tools"][0]

        def make_tool(name, caller_cls):
            t = deepcopy(base_tool)
            t["name"] = name
            t["lineage"]["calls"][0]["caller"] = f"{caller_cls}.run:()Ljava/lang/String;"
            t["revision"] = digest(t["lineage"])
            return t

        t_alpha = make_tool("alpha_tool", "sgai/trade/OrderService")
        t_beta = make_tool("beta_tool", "sgai/settle/ClearService")

        u_multi = deepcopy(base)
        u_multi["knowledge"].update(unit="TRD-01", title="多工具双向单元")
        u_multi["logic_ir"]["group"] = "现货交易"
        u_multi["logic_ir"]["tools"] = [t_alpha, t_beta]
        u_multi["logic_ir"]["mappings"] = [
            {"model": "d5000.SourceOrder", "column": "order_id", "field": "id", "role": "input"},
            {"model": "d5000.TargetTrade", "column": "trade_val", "field": "val", "role": "output"},
        ]

        u_peer = deepcopy(base)
        u_peer["knowledge"].update(unit="TRD-02", title="消费交易表单元")
        u_peer["logic_ir"]["group"] = "现货交易"
        u_peer["logic_ir"]["tools"] = [t_alpha]
        u_peer["logic_ir"]["mappings"] = [
            {"model": "d5000.TargetTrade", "column": "trade_val", "field": "in_val", "role": "input"}
        ]

        g = build_graph([("m1", u_multi), ("p1", u_peer)])
        idx = Projection(g)

        # Unit hub: multiple tools + split input/output models + group peers
        u1_id = next(n["id"] for n in g["nodes"] if n.get("draft") == "m1")
        u1_view = idx.view(focus=u1_id, mode="focus")
        u1_hub = u1_view["hub"]
        self.assertEqual(u1_hub["group"], "现货交易")
        self.assertEqual(u1_hub["total_tools"], 2)
        self.assertEqual([m["label"] for m in u1_hub["input_models"]], ["d5000.SourceOrder"])
        self.assertEqual([m["label"] for m in u1_hub["output_models"]], ["d5000.TargetTrade"])
        self.assertEqual(u1_hub["peers"]["total"], 1)

        # Model hub: separates writers (output) from readers (input) grouped by unit.group
        target_model = next(n["id"] for n in g["nodes"] if n["label"] == "d5000.TargetTrade")
        m_view = idx.view(focus=target_model, mode="focus")
        self.assertEqual(m_view["hub"]["writers"]["total"], 1)
        self.assertEqual(m_view["hub"]["readers"]["total"], 1)
        self.assertEqual(m_view["hub"]["writers"]["groups"][0]["group"], "现货交易")

        # JAR hub: multi-module distillation & module filtering
        jar_id = next(n["id"] for n in g["nodes"] if n["kind"] == "jar")
        jar_view = idx.view(focus=jar_id, mode="focus")
        mod_names = {m["module"] for m in jar_view["hub"]["modules"]}
        self.assertIn("sgai.trade", mod_names)
        self.assertIn("sgai.settle", mod_names)
        filtered_jar = idx.view(focus=jar_id, mode="focus", module="sgai.trade")
        self.assertEqual(filtered_jar["right"]["total"], 1)

        # Cluster overview & outline dimensions work cleanly on large graphs too
        large_idx = Projection(build_graph(examples(30)))
        cluster_view = large_idx.view(mode="cluster", group_by="jar")
        self.assertEqual(cluster_view["mode"], "cluster")
        self.assertTrue(len(cluster_view["cluster_graph"]["nodes"]) > 0)
        self.assertTrue(len(cluster_view["cluster_graph"]["edges"]) > 0)
        self.assertEqual(large_idx.view(group_by="domain")["outline"]["group_by"], "domain")
        self.assertEqual(large_idx.view(group_by="jar")["outline"]["group_by"], "jar")
        self.assertEqual(large_idx.view(group_by="model")["outline"]["group_by"], "model")

    def test_lineage_focus_page_expands_without_losing_other_pages(self):
        index = Projection(build_graph(examples(25)), "draft")
        model = next(iter(index.model_units))
        for only in (False, True):
            view = index.view(mode="lineage", focus=model, only_linked=only)
            col = view["columns"]["unit"]
            self.assertEqual((col["total"], col["pages"], len(col["items"])), (25, 1, 25))
        last = index.view(mode="lineage", unit_page=3)["columns"]["unit"]
        selected = last["items"][0]
        pages = [
            index.view(mode="lineage", focus=selected, unit_page=i,
                       focus_pages={"unit": 3})["columns"]["unit"]
            for i in range(4)
        ]
        self.assertEqual([p["page"] for p in pages], [0, 1, 2, 3])
        self.assertEqual(pages[0]["items"][0], selected)
        self.assertEqual([len(p["items"]) for p in pages], [8, 8, 8, 1])
        self.assertEqual(len({u for page in pages for u in page["items"]}), 25)
        for bad in ([], {"unit": -1}, {"model": True}, {"unknown": 0}):
            with self.assertRaises(ValueError):
                index.view(mode="lineage", focus_pages=bad)

    def test_value_paths_only_in_unit_perspective_without_shared_peers(self):
        graph = build_graph(examples(20))
        units = [n for n in graph["nodes"] if n["kind"] == "unit" and n["scope"] == "draft"]
        for i, unit in enumerate(units):
            unit["derived"] = {"candidate": i, "entry": f"demo.App.read{i}:()I"}
        a, b, c, peer = [u["id"] for u in units[-4:]]
        for source, target in [(a, b), (b, c), (peer, c)]:
            graph["edges"].append(dict(source=source, target=target, relation="returns_to",
                                       site=0, offset=1))
        index = Projection(graph, "draft")
        default = index.view(mode="lineage")["columns"]["unit"]["items"]
        self.assertEqual(default[:2], [c, b])
        view = index.view(mode="lineage", focus=a)
        self.assertEqual(view["columns"]["unit"]["items"][0], c)
        self.assertEqual(view["columns"]["unit"]["items"][:3], [c, b, a])
        self.assertEqual(view["unit_levels"], {b: {"upstream": 1}, c: {"upstream": 2}})
        self.assertNotIn("returns_to", {e["relation"] for e in view["edges"]})
        ego = index.view(mode="ego", focus=a, hops=2)
        self.assertEqual(ego["unit_view"], "combined")
        self.assertTrue(ego["left"]["items"] and ego["right"]["items"])
        self.assertEqual(ego["value_groups"]["up"], [b])
        self.assertEqual(ego["value_groups"]["up2"], {b: [c]})
        self.assertNotIn(peer, {n["id"] for n in ego["nodes"]})
        self.assertEqual(len(ego["nodes"]), len({n["id"] for n in ego["nodes"]}))
        self.assertIn("returns_to", {e["relation"] for e in ego["edges"]})
        ego = index.view(mode="ego", focus=a, hops=2, unit_view="values")
        self.assertEqual({n["id"] for n in ego["nodes"]}, {a, b, c})
        self.assertEqual({e["relation"] for e in ego["edges"]}, {"returns_to"})
        self.assertEqual({(e["source"], e["target"], e["dependent"]) for e in ego["edges"]},
                         {(a, b, b), (b, c, c)})
        resources = index.view(mode="ego", focus=b, unit_view="resources", hops=2)
        self.assertNotIn("returns_to", {e["relation"] for e in resources["edges"]})
        self.assertEqual(index.view(mode="ego", focus=c)["value_groups"]["down"], [b, peer])
        single = index.view(mode="ego", focus=b, unit_view="center")
        self.assertEqual([n["id"] for n in single["nodes"]], [b])
        self.assertEqual(single["edges"], [])
        with self.assertRaises(ValueError):
            index.view(mode="ego", unit_view="bad")
        self.assertNotIn(peer, view["linked_ids"])
        self.assertEqual(view["columns"]["unit"]["total"], 20)
        linked = index.view(mode="lineage", focus=b, only_linked=True)
        self.assertEqual(linked["columns"]["unit"]["items"], [c, b, a])
        self.assertEqual(linked["unit_levels"], {a: {"downstream": 1}, c: {"upstream": 1}})
        last = index.view(mode="lineage", focus=c, focus_pages={"unit": 2})
        chain = last["columns"]["unit"]["items"]
        self.assertEqual(chain[0], c)
        self.assertEqual(set(chain[1:3]), {b, peer})
        self.assertEqual(chain[3], a)
        self.assertEqual(last["columns"]["unit"]["page"], 0)
        model = linked["columns"]["model"]["items"][0]
        reverse = index.view(mode="lineage", focus=model, column="status", role="output")
        self.assertEqual(reverse["columns"]["model"]["items"][0], model)
        self.assertTrue(reverse["columns"]["unit"]["items"])
        self.assertTrue(all(i in reverse["linked_ids"] for i in reverse["columns"]["tool"]["items"]))

        graph["edges"].append(dict(source=c, target=a, relation="returns_to", site=1, offset=2))
        cycle = Projection(graph, "draft").view(mode="lineage", focus=a)
        self.assertEqual(cycle["unit_levels"][b], {"downstream": 2, "upstream": 1})

    def test_lineage_catalog_tree_and_ego_two_hop_projections(self):
        # 1. Default graph has NO explicit groups -> flat under hub:units (never fake "省间通道" group)
        base_idx = Projection(build_graph([]))
        self.assertFalse(base_idx.has_explicit_groups)
        cat_default = base_idx.view(mode="catalog")
        self.assertEqual(cat_default["mode"], "catalog")
        unit_children = cat_default["catalog_tree"]["children"]["hub:units"]
        self.assertTrue(all(cid.startswith("unit:") for cid in unit_children))

        # 2. Large multi-column lineage pagination + only_linked isolation
        large_idx = Projection(build_graph(examples(25)))
        lin_page0 = large_idx.view(mode="lineage", unit_page=0)
        self.assertEqual(lin_page0["mode"], "lineage")
        self.assertEqual(len(lin_page0["columns"]["unit"]["items"]), 8)
        self.assertGreater(lin_page0["columns"]["unit"]["pages"], 1)
        lin_only = large_idx.view(mode="lineage", focus=lin_page0["center"]["id"], only_linked=True)
        self.assertEqual(len(lin_only["columns"]["unit"]["items"]), 1)

        # 3. Authored unit + 2-hop Ego drill-down + explicit grouping directory
        doc = sample_document()
        authored = deepcopy(doc)
        authored["knowledge"].update(unit="MAN-01", title="手工规则A")
        authored["logic_ir"]["group"] = "交易规则域"
        authored["logic_ir"]["tools"] = []
        authored["logic_ir"]["mappings"] = [
            {"model": "d5000.Channel", "column": "cap", "field": "cap", "role": "output"}
        ]
        peer = deepcopy(doc)
        peer["knowledge"].update(unit="MAN-02", title="消费通道规则")
        peer["logic_ir"]["mappings"] = [
            {"model": "d5000.Channel", "column": "cap", "field": "in_cap", "role": "input"}
        ]
        idx = Projection(build_graph([("man1", authored), ("peer1", peer)]))
        self.assertTrue(idx.has_explicit_groups)

        cat = idx.view(mode="catalog")
        self.assertIn("grp:交易规则域", cat["catalog_tree"]["children"]["hub:units"])
        self.assertIn("grp:ungrouped", cat["catalog_tree"]["children"]["hub:units"])

        man_id = next(n["id"] for n in idx.nodes.values() if n.get("draft") == "man1")
        peer_id = next(n["id"] for n in idx.nodes.values() if n.get("draft") == "peer1")
        ego2 = idx.view(mode="ego", focus=man_id, hops=2)
        self.assertEqual(ego2["mode"], "ego")
        self.assertEqual(ego2["hops"], 2)
        self.assertIn("手工编写", ego2["left_hint"])
        right2_flat = [uid for sub in ego2["right2"].values() for uid in sub]
        self.assertIn(peer_id, right2_flat)
