# Physical-Optimal Chopsticks 設計書

**状態:** 段階1実装中・人間レビューによる embodiment 更新  
**目的:** 人間型ハンドを用いた物理シミュレーション上で、食品の把持・搬送性能を最大化する箸形状を探索する。

---

## 1. 研究目的

本研究では、人間の手の形状・関節配置・可動域を近似する simulation-only hand を代理身体として用い、食品操作に適した箸形状を探索する。

最終的な目的は、ロボット専用のツール形状を作ることではなく、

**human-like embodiment 上で得られた physical-optimal な箸候補を、人間用カトラリー設計へ還元すること**

である。

初期実験では、人間への直接一般化は主張しない。  
得られた形状はあくまで **human-like embodiment 上で有望な candidate** として扱う。

---

## 2. 研究仮説

人間型ハンドの embodiment と食品操作タスクを固定したとき、

**一般的な箸よりも、複数種類の食品を安定して把持・搬送し、かつ必要な接触力・制御負荷を抑えられる箸 geometry を simulation 上から探索できる。**

初期実験で答える問いは以下に限定する。

> 人間型ハンドによる食品操作性能を目的関数にすると、既存の箸とは異なる geometry へ最適化されるのか？

---

## 3. 先行研究との位置づけ

本研究は以下の交点に位置する。

- SIGGRAPH 2022 `Learning to Use Chopsticks in Diverse Gripping Styles`
  - 人間型ハンド + 箸 + MuJoCo + DRL
  - 主な探索対象は箸の保持姿勢と制御
  - 箸 geometry 自体は固定

- Tool morphology / policy co-design 系研究
  - task reward に基づき tool geometry と controller を最適化
  - 箸、人間型ハンド、人間用カトラリーへの還元は主対象ではない

- Chopstick ergonomics 系研究
  - 人間被験者を用いて長さ、径、断面、先端形状等を比較
  - simulation / RL による形状探索ではない

本研究では、

```text
human-like hand
    +
chopstick manipulation
    +
tool morphology optimization
    +
learned control policy
    +
food manipulation
```

を同一の実験系に置く。

---

## 4. Simulation Environment

### Simulator

**MuJoCo**

### Hand

**MyoHand 骨格 + 独自の外皮・接触形状**

段階1の人間レビューにより、ORCA から MyoHand の骨格・関節構造を土台とする simulation-only hand へ方針を変更する。ロボットとしての製造・モータ配置コストは研究対象外とするが、無限の力・速度や非物理的な接触は許さない。

- MyoHand の解剖学的な関節構造を土台として採用
- 掌・手の甲・指腹・親指基部・爪を含む外形と接触形状を独自に再構成
- ユーザーの左右の手を個人用の外形・運動 reference とする案を検討中（撮影・保存条件は未確定）
- 写真だけでは骨内部の関節軸や皮膚の硬さ・摩擦を GT としない
- 駆動方式、接触離散化、可動域の個人適合は相談して確定
- 手モデルをレビュー・固定してから箸形状を比較し、hand morphology を箸と同時に最適化しない

当初の ORCA モデルと既存 MyoHand 接触形状は比較用に保存する。モデル更新はまだ実装されていない。詳細: [MyoHand review](myohand-review.md) / [Personal hand reconstruction](personal-hand-reconstruction.md)。

### Wrist / Arm

初期実験では実在ロボットアームを追加しない。

採用 hand の root に、

**6-DoF kinematic wrist/root**

を追加し、手全体の並進・回転を操作可能にする。

目的は腕そのものを研究対象にすることではなく、

> 人間の腕が手を目的位置まで運べる

という能力のみを抽象化することである。

---

## 5. Task

初期タスクは1種類に固定する。

## Plate → Bowl Food Relocation

```text
food on plate
    ↓
approach
    ↓
pinch with chopsticks
    ↓
lift
    ↓
transport
    ↓
release into target bowl
```

### Episode initial state

episode 開始時点で、

- 採用 hand は箸を既に保持している
- holding pose は固定
- food object は source plate 上に存在
- target bowl の位置は既知

とする。

### 初期実験で最適化しないもの

以下は固定する。

- 箸の持ち方
- grasp style
- finger placement strategy
- arm morphology
- hand morphology

研究変数は **箸 geometry** に限定する。

---

## 6. Food Distribution

初期実験ではリアル食品 mesh や deformable simulation を使わない。

食品が箸に要求する代表的な物理特性を、少数の rigid objects で近似する。

### Object classes

1. **Sphere**
   - grape
   - cherry tomato
   - 丸く滑りやすい食品

2. **Cube**
   - tofu
   - diced food
   - 角形食品

3. **Capsule**
   - sausage
   - elongated food
   - 細長い食品

4. **Flat rounded slab**
   - sliced food
   - flat / slippery pieces
   - 薄い食品

### Domain Randomization

episode ごとに以下を randomize する。

- object size
- mass
- friction
- initial position
- initial orientation

### Fragility

各 object に簡易的な fragility threshold を設定する。

contact force が threshold を超えた場合、

- task 自体は継続可能
- geometry score 上では penalty

とする。

これにより、

- 滑りにくさ
- 把持安定性
- 食品を潰しにくいこと

を同時に評価する。

---

## 7. Chopstick Geometry

初期実験では自由形状 mesh を探索しない。

1本の箸を **parameterized tapered rod** として生成する。

2本は同一 geometry とする。

### Shape parameter

\[
\theta =
[L,\ D_h,\ D_t,\ \alpha]
\]

- `L`: chopstick length
- `D_h`: handle-side diameter
- `D_t`: tip diameter
- `alpha`: taper profile

### 初期固定

- cross-section: 円形
- material: 固定
- density: 固定
- surface friction: 固定
- left/right geometry: 同一
- groove: なし
- curvature: なし

### 初期 search range

実装上の探索範囲として以下を使用する。

```text
Length L
180 – 280 mm

Handle diameter Dh
4 – 10 mm

Tip diameter Dt
2 – 8 mm

Taper alpha
実装時に正規化された連続値として定義
```

この範囲を human ergonomic range とは主張しない。  
初期 shape search の工学的 bound として扱う。

---

## 8. Baseline Chopsticks

最低限、以下を比較する。

### Baseline A — Human-reviewed project baseline

```text
Length:          180 mm
Handle diameter: 6 mm
Tip diameter:    4.5 mm
Taper alpha:    0.5 (linear)
```

段階1の可視化レビューで、元の240 mm・柄径6 mm・先端径4 mmの直線テーパーから先端側25%を切り落とした形状を採用。自宅の実際の箸との比較に基づく人間の修正であり、この180 mm形状を人間工学研究で検証済みとは主張しない。

**Original ergonomic reference A**（240 mm / 6 mm / 4 mm）は比較用に保持し、採用 baseline と区別して保存・評価する。直線テーパーの切断なので、採用形状は元の4パラメータ族で厳密に表現でき、探索変数や範囲は増やさない。

### Baseline B — SIGGRAPH 2022 reference

```text
Length: 260 mm
Radius: 4 mm
```

Robot Learning における chopstick manipulation 先行研究との比較点。

### Baseline C — Random geometry

search range からランダムに生成した形状。

### Candidate D — Optimized geometry

本研究の shape optimizer が得た形状。

---

## 9. Policy

箸 geometry ごとに独立した policy を最初から学習しない。

**morphology-conditioned universal policy**

を1つ学習する。

\[
\pi(a_t | s_t, \theta)
\]

### RL algorithm

初期実装:

**PPO**

### Observation

```text
hand joint positions
hand joint velocities

wrist/root pose
wrist/root velocity

chopstick poses
chopstick velocities

food pose
food velocity

target bowl pose

chopstick geometry parameters θ
```

### Action

```text
hand actuator commands (駆動方式は未確定)
+
6-DoF wrist/root command
```

### Geometry conditioning

policy は現在使用している箸の geometry parameter `θ` を常に observation として受け取る。

training 中は episode ごとに異なる geometry を sample する。

目的は、

> geometry ごとに policy training quality が違うために shape comparison が壊れる

ことを避けることである。

---

## 10. Policy Training Reward

policy の学習 reward と、箸 geometry の最終 score は分離する。

RL reward は dense にしてよい。

概念的には以下を含む。

```text
+ approach food
+ suitable chopstick placement
+ successful pinch
+ stable lift
+ transport toward target
+ release inside bowl

- food drop
- excessive contact force
- excessive actuator effort
- task timeout
```

reward の目的は policy learning を成立させることであり、  
その値自体を「良い箸」の最終評価には使わない。

---

## 11. Geometry Score

shape optimization 用の score は解釈可能な指標から構成する。

概念形:

\[
S(\theta)
=
w_s S_{success}
-
w_d N_{drop}
-
w_f F_{excess}
-
w_e E_{control}
\]

### Main metric

**Task Success Rate**

### Secondary metrics

- grasp success rate
- transport success rate
- drop rate
- completion time
- peak contact force
- accumulated contact force
- actuator effort
- wrist/root motion cost

評価時には scalar score だけでなく、これらを個別に保存する。

これにより、

- success は高いが食品を強く挟む
- success は同等だが hand effort が小さい
- 特定 object class に極端に強い

といった trade-off を確認可能にする。

---

## 12. Shape Optimization

箸形状探索は RL action space に直接入れない。

**inner-loop controller + outer-loop geometry optimizer**

とする。

```text
chopstick geometry θ
        ↓
morphology-conditioned policy
        ↓
rollouts over food distribution
        ↓
geometry score S(θ)
        ↓
shape optimizer
        ↓
next θ
```

### Initial optimizer

**Bayesian Optimization**

初期 shape space が4次元と小さいため、まず BO を使用する。

必要になった場合のみ CMA-ES 等を比較する。

---

## 13. Training / Search Flow

```text
1. parameterized chopstick generator を実装

2. human-hand ChopstickRelocationEnv を実装

3. geometry randomization 下で
   morphology-conditioned PPO を学習

4. controller を固定

5. candidate geometry を生成

6. 各 geometry を
   複数 food / random condition で rollout

7. geometry score を計算

8. Bayesian Optimization で次候補を選択

9. search を反復

10. held-out conditions で
    baseline と optimized geometry を比較
```

---

## 14. Evaluation

shape search に使用しなかった固定 test conditions を用いる。

### 初期評価量

各 geometry:

```text
4 object classes
×
25 held-out random conditions

=
100 episodes
```

同一 geometry 間の比較では同じ random seed / initial conditions を使用する。

### Comparison

最低限、

```text
Human-reviewed project baseline (180 mm)
Original ergonomic reference (240 mm)
SIGGRAPH 2022 baseline
Random geometry
Optimized geometry
```

を比較する。

### Primary result

最初に見る結果は、

**optimized geometry が baseline より held-out task success を改善するか**

である。

次に、

- contact force
- effort
- drop
- object class 別 performance

を見る。

---

## 15. 初期実験の成功条件

初期実験では、人間への実機検証まで要求しない。

以下が確認できれば simulation experiment として成立とする。

1. 採用 human-hand model が固定 holding pose から複数食品形状を箸で把持・搬送できる
2. morphology-conditioned policy が複数 chopstick geometry に対応できる
3. geometry によって task performance に再現可能な差が出る
4. shape optimizer が random search ではない一貫した候補を発見する
5. optimized geometry を held-out conditions で baseline と比較できる

---

## 16. 初期実験で扱わないもの

以下は初期実装に含めない。

- deformable food
- real food meshes
- liquid
- chewing / cutting
- chopstick material optimization
- surface texture optimization
- grooves
- square / octagonal cross-section
- curved chopsticks
- asymmetric chopstick pair
- chopstick grasp pose optimization
- hand morphology optimization
- multi-hand comparison
- sim-to-real policy transfer
- human subject evaluation

これらは、基本 shape-search loop が成立してから必要に応じて追加する。

---

## 17. 最初に実装する最小系

```text
MuJoCo
+
MyoHand skeleton + custom surface/contact model
+
6-DoF kinematic wrist
+
fixed chopstick grasp
+
4-parameter chopstick geometry
+
4 rigid food classes
+
morphology-conditioned PPO
+
Bayesian Optimization
+
held-out 100 rollout evaluation
```

初期実装では、この closed loop が最後まで通ることを最優先する。

---

## 18. Research Principle

本研究では、

**「より複雑な simulator を作ること」ではなく、「人間型 embodiment を評価器として tool geometry に有意味な最適化信号を与えられるか」**

を中心に置く。

設計上の追加要素は、実際の実験で必要性が確認された場合にのみ導入する。
