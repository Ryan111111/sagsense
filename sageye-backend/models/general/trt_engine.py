import numpy as np
import pycuda.driver as cuda
import tensorrt as trt


class TensorRTModel:
    """TensorRT engine wrapper compatible with TRT 8/9 (bindings) and TRT 10+ (tensors)."""

    def __init__(self, engine_path, gpu_id=0):
        self.logger = trt.Logger(trt.Logger.ERROR)
        trt.init_libnvinfer_plugins(self.logger, "")
        self.gpu_id = gpu_id
        self.engine = None
        self.context = None
        self.context_cuda = None
        self.stream = None
        self.inputs: list[dict] = []
        self.outputs: list[dict] = []
        self.bindings: list[int] = []
        self.input_names: list[str] = []
        self.output_names: list[str] = []
        self.output_shape: list[int] = []
        self._use_tensor_api = False

        self.initialize_cuda()
        try:
            self.engine = self.load_engine(engine_path)
            self.context = self.engine.create_execution_context()
            self._use_tensor_api = hasattr(self.engine, "num_io_tensors")
            if self._use_tensor_api:
                self._allocate_tensor_buffers()
            else:
                self._allocate_binding_buffers()
            self.output_shape = self.get_output_shape()
        except Exception:
            self.close()
            raise
        finally:
            if self.context_cuda is not None:
                self.context_cuda.pop()

    def initialize_cuda(self):
        cuda.init()
        device = cuda.Device(self.gpu_id)
        self.context_cuda = device.make_context()

    def load_engine(self, engine_path):
        with open(engine_path, "rb") as handle, trt.Runtime(self.logger) as runtime:
            return runtime.deserialize_cuda_engine(handle.read())

    def _allocate_tensor_buffers(self):
        self.stream = cuda.Stream()
        for index in range(self.engine.num_io_tensors):
            name = self.engine.get_tensor_name(index)
            shape = tuple(self.engine.get_tensor_shape(name))
            dtype = trt.nptype(self.engine.get_tensor_dtype(name))
            size = trt.volume(shape)
            host_mem = cuda.pagelocked_empty(size, dtype)
            device_mem = cuda.mem_alloc(host_mem.nbytes)
            buffer = {"host": host_mem, "device": device_mem, "name": name}
            if self.engine.get_tensor_mode(name) == trt.TensorIOMode.INPUT:
                self.inputs.append(buffer)
                self.input_names.append(name)
            else:
                self.outputs.append(buffer)
                self.output_names.append(name)

    def _allocate_binding_buffers(self):
        self.stream = cuda.Stream()
        for binding in self.engine:
            size = trt.volume(self.engine.get_binding_shape(binding))
            dtype = trt.nptype(self.engine.get_binding_dtype(binding))
            host_mem = cuda.pagelocked_empty(size, dtype)
            device_mem = cuda.mem_alloc(host_mem.nbytes)
            self.bindings.append(int(device_mem))
            if self.engine.binding_is_input(binding):
                self.inputs.append({"host": host_mem, "device": device_mem, "name": binding})
            else:
                self.outputs.append({"host": host_mem, "device": device_mem, "name": binding})

    def infer(self, input_data):
        self.context_cuda.push()
        try:
            if self._use_tensor_api:
                return self._infer_tensor_api(input_data)
            return self._infer_binding_api(input_data)
        finally:
            self.context_cuda.pop()

    def _infer_tensor_api(self, input_data):
        input_name = self.input_names[0]
        output_name = self.output_names[0]

        input_shape = tuple(int(v) for v in input_data.shape)
        self.context.set_input_shape(input_name, input_shape)

        np.copyto(self.inputs[0]["host"], input_data.ravel())
        cuda.memcpy_htod_async(
            self.inputs[0]["device"],
            self.inputs[0]["host"],
            self.stream,
        )
        self.context.set_tensor_address(input_name, int(self.inputs[0]["device"]))
        self.context.set_tensor_address(output_name, int(self.outputs[0]["device"]))
        self.context.execute_async_v3(self.stream.handle)
        cuda.memcpy_dtoh_async(
            self.outputs[0]["host"],
            self.outputs[0]["device"],
            self.stream,
        )
        self.stream.synchronize()

        output_shape = tuple(self.context.get_tensor_shape(output_name))
        return self.outputs[0]["host"].reshape(output_shape)

    def _infer_binding_api(self, input_data):
        input_shape = self.get_input_shape()
        input_shape[0] = input_data.shape[0]
        self.context.set_binding_shape(0, input_shape)

        np.copyto(self.inputs[0]["host"], input_data.ravel())
        cuda.memcpy_htod_async(
            self.inputs[0]["device"],
            self.inputs[0]["host"],
            self.stream,
        )
        self.context.execute_async_v2(
            bindings=self.bindings,
            stream_handle=self.stream.handle,
        )
        cuda.memcpy_dtoh_async(
            self.outputs[0]["host"],
            self.outputs[0]["device"],
            self.stream,
        )
        self.stream.synchronize()

        output_shape = list(self.get_output_shape())
        output_shape[0] = input_data.shape[0]
        return self.outputs[0]["host"].reshape(output_shape)

    def get_input_shape(self):
        if self._use_tensor_api:
            return list(self.engine.get_tensor_shape(self.input_names[0]))
        for binding in self.engine:
            if self.engine.binding_is_input(binding):
                return list(self.engine.get_binding_shape(binding))
        raise RuntimeError("No input tensor found in TensorRT engine")

    def get_output_shape(self):
        if self._use_tensor_api:
            return list(self.engine.get_tensor_shape(self.output_names[0]))
        for binding in self.engine:
            if not self.engine.binding_is_input(binding):
                return list(self.engine.get_binding_shape(binding))
        raise RuntimeError("No output tensor found in TensorRT engine")

    def close(self):
        if self.context_cuda is not None:
            try:
                while True:
                    self.context_cuda.pop()
            except cuda.LogicError:
                pass
            self.context_cuda = None
        self.context = None
        self.engine = None
        self.stream = None
        self.inputs = []
        self.outputs = []
        self.bindings = []

    def __del__(self):
        self.close()
