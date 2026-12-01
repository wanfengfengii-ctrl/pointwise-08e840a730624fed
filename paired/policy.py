import os

# 全服务统一的共听等候口径：wait 为等候并报对席欠拍，assist 为代播对席一个前置拍。
# 固定在进程级别，同一场景所有 /paired-step 都沿用同一口径。
POLICY = os.environ.get('PAIRED_POLICY', 'wait')
if POLICY not in ('wait', 'assist'):
    POLICY = 'wait'
