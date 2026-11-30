"""发行版本开关。

OPEN_SOURCE = True（默认，开源本地版）：
  客户端只用本地账号，内容直接读内置的明文内容库；
  不校验发布签名、不加载 native 授权 DLL、不需要原发布者私钥。

把这里改成 False 可以回到原来的封闭版构建（EXE 尾部封印 + native 授权守卫），
但那条路径仍需要原发布者的 owner-provisioning 私钥。
"""

OPEN_SOURCE = True
