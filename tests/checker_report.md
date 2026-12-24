# Checker results on saved answers

| Run | verified | corrected | unverified | not_found |
|---|---|---|---|---|
| answers/qwen3_4b-instruct_gpu | 44 | 1 | 0 | 10 |
| v1_padded/qwen2.5_7b_gpu | 41 | 2 | 0 | 5 |
| v1_padded/qwen3_1.7b_cpu2 | 6 | 0 | 0 | 1 |
| v1_padded/qwen3_1.7b_cpu4 | 6 | 0 | 0 | 1 |
| v1_padded/qwen3_1.7b_gpu | 37 | 5 | 1 | 5 |
| v1_padded/qwen3_4b-instruct_cpu2 | 5 | 1 | 0 | 1 |
| v1_padded/qwen3_4b-instruct_cpu4 | 5 | 1 | 0 | 1 |
| v1_padded/qwen3_4b-instruct_gpu | 40 | 3 | 1 | 4 |
| v2_capped/qwen2.5_7b_cpu2 | 5 | 1 | 0 | 1 |
| v2_capped/qwen2.5_7b_gpu | 41 | 2 | 1 | 4 |
| v2_capped/qwen3_4b-instruct_cpu2 | 5 | 1 | 0 | 1 |
| v2_capped/qwen3_4b-instruct_cpu4 | 5 | 1 | 0 | 1 |
| v2_capped/qwen3_4b-instruct_gpu | 42 | 2 | 0 | 4 |
| v3_before_checker/qwen3_4b-instruct_cpu2 | 6 | 0 | 0 | 1 |
| v3_before_checker/qwen3_4b-instruct_gpu | 44 | 0 | 1 | 4 |

## Every answer not passed as verified

| Run | Question | Status | Why | Answer |
|---|---|---|---|---|
| answers/qwen3_4b-instruct_gpu | Bearing capacity factors for different angles of shearing re | corrected | 0.67 cited [4] but found in [5] | 'Bearing capacity factors for different angles of shearing resistance are given in Table 3.7, which lists the values of Nc, Nq, and Ny for angles of shearing res' |
| v1_padded/qwen2.5_7b_gpu | How many pounds are there in one kilogram? | corrected | 2.204 62 cited [3] but found in [5]; 2.204 cited [3] but found in [5]; 62 cited [3] but found in [5] | 'According to the sources provided, one kilogram is equal to approximately 2.204 62 pounds [3].' |
| v1_padded/qwen2.5_7b_gpu | How do you choose the diameter of a tube well? | corrected | 100 cited [1] but found in [3]; 150 cited [1] but found in [3] | 'To choose the diameter of a tube well, the well diameter must be selected to satisfy two requirements: the well casing must be large enough to accommodate the p' |
| v1_padded/qwen2.5_7b_gpu | How many years can a well keep producing water if it is main | not_found | said not found | 'NOT FOUND' |
| v1_padded/qwen3_1.7b_gpu | Rule of thumb for how many kg of reinforcement steel per cub | corrected | 78 cited [2] but found in [1]; 2 cited [2] but found in [1]; 157 cited [2] but found in [1]; 235 cited [2] but found in [1] | 'The rule of thumb for the quantity of reinforcement steel per cubic metre of RCC is approximately 80-110 kg for medium to heavily reinforced structures [2]. For' |
| v1_padded/qwen3_1.7b_gpu | How many angle valves does a typical bathroom need for the b | corrected | five cited [1] but found in [2]; 20 cited [1] but found in [2]; five cited [1] but found in [2] | 'According to Table 11.29 in Part 1, clause 11.12.7, a typical bathroom requires **five angle valves** for the basin mixer and geyser. These include:  \n1. An ang' |
| v1_padded/qwen3_1.7b_gpu | How many pascals is one newton per square millimetre? | corrected | 6 cited [1] but found in [2]; 6 cited [1] but found in [2] | 'One newton per square millimetre is equal to 10^6 pascals. This is because 1 square millimetre is equal to 10^(-6) square metres, and thus 1 N/mm² = 1 N/(10^(-6' |
| v1_padded/qwen3_1.7b_gpu | Minimum thickness of insulation for roofs in a hot dry clima | not_found | said not found | 'The minimum thickness of insulation for roofs in a hot dry climate is specified in Table 1.11, which provides optimum thickness values for both flat and sloped ' |
| v1_padded/qwen3_1.7b_gpu | Bearing capacity factors for different angles of shearing re | unverified | no valid citation | 'The bearing capacity factors for different angles of shearing resistance are provided in Table 3.7, which is located in Part 1, clause 3.11.4.3, page 200. The f' |
| v1_padded/qwen3_1.7b_gpu | Which type of polyester is most important for building purpo | corrected | 21.11 cited [2] but found in [1] | 'The most important type of polyester for building purposes is unsaturated polyester, which forms the basic constituent of reinforced plastics discussed in 21.11' |
| v1_padded/qwen3_1.7b_gpu | Which flat glass has replaced sheet glass and plate glass? | corrected | two cited [2] but found in [1] | 'The flat glass that has replaced sheet glass and plate glass is **float glass**. This is stated in [2], where it is mentioned that float glass has completely re' |
| v1_padded/qwen3_4b-instruct_cpu2 | What percentage of the earth's water is in the oceans? | corrected | 97 cited [2] but found in [1] | "97% of earth's water exists in the oceans [2]." |
| v1_padded/qwen3_4b-instruct_cpu4 | What percentage of the earth's water is in the oceans? | corrected | 97 cited [2] but found in [1] | "97% of earth's water exists in the oceans [2]." |
| v1_padded/qwen3_4b-instruct_gpu | What percentage of the earth's water is in the oceans? | corrected | 97 cited [2] but found in [1] | "97% of earth's water exists in the oceans [2]." |
| v1_padded/qwen3_4b-instruct_gpu | How many angle valves does a typical bathroom need for the b | corrected | four cited [1] but found in [2] | 'A typical bathroom needs two angle valves for the basin mixer: one on the inlet and one on the outlet pipes [1]. For the geyser, one angle valve is usually suff' |
| v1_padded/qwen3_4b-instruct_gpu | How many pascals is one newton per square millimetre? | unverified | 1,000,000 | 'One newton per square millimetre is equal to 1,000,000 pascals (1 N/mm² = 1 MPa = 10⁶ Pa) [1].' |
| v1_padded/qwen3_4b-instruct_gpu | Bearing capacity factors for different angles of shearing re | corrected | 0 cited [1] but found in [4]; 50 cited [1] but found in [4]; 0.67 cited [1] but found in [5] | 'Bearing capacity factors for different angles of shearing resistance are given in Table 3.7, which provides values of Nc, Nq, and Ny for angles of shearing resi' |
| v2_capped/qwen2.5_7b_cpu2 | How many pounds are there in one kilogram? | corrected | 2.204 62 cited [3] but found in [5]; 2.204 cited [3] but found in [5]; 62 cited [3] but found in [5] | 'According to the sources provided, one kilogram is equal to approximately 2.204 62 pounds [3].' |
| v2_capped/qwen2.5_7b_gpu | How many pascals is one newton per square millimetre? | unverified | 1,000,000 | '1 N/mm² = 1,000,000 Pa [1].' |
| v2_capped/qwen2.5_7b_gpu | How many pounds are there in one kilogram? | corrected | 2.204 62 cited [3] but found in [5]; 2.204 cited [3] but found in [5]; 62 cited [3] but found in [5] | 'According to the sources provided, one kilogram is equal to approximately 2.204 62 pounds [3].' |
| v2_capped/qwen2.5_7b_gpu | How do you choose the diameter of a tube well? | corrected | 50 cited [3] but found in [1] | 'To choose the diameter of a tube well, the well diameter must be selected to satisfy two requirements: the well casing must be large enough to accommodate the p' |
| v2_capped/qwen3_4b-instruct_cpu2 | What percentage of the earth's water is in the oceans? | corrected | 97 cited [2] but found in [1] | "97% of earth's water exists in the oceans [2]." |
| v2_capped/qwen3_4b-instruct_cpu4 | What percentage of the earth's water is in the oceans? | corrected | 97 cited [2] but found in [1] | "97% of earth's water exists in the oceans [2]." |
| v2_capped/qwen3_4b-instruct_gpu | What percentage of the earth's water is in the oceans? | corrected | 97 cited [2] but found in [1] | "97% of earth's water exists in the oceans [2]." |
| v2_capped/qwen3_4b-instruct_gpu | How many angle valves does a typical bathroom need for the b | corrected | four cited [1] but found in [2] | 'A typical bathroom needs two angle valves for the basin mixer: one on the inlet and one on the outlet pipes [1]. For the geyser, one angle valve is usually suff' |
| v3_before_checker/qwen3_4b-instruct_gpu | How many pascals is one newton per square millimetre? | unverified | 1,000,000 | 'One newton per square millimetre (N/mm²) is equal to 1,000,000 pascals (Pa), because 1 N/mm² = 1 × 10⁶ Pa [1].' |