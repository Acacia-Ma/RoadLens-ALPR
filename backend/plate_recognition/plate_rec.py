import cv2
import numpy as np
import torch

from plate_recognition.plateNet import myNet_ocr_color

PLATE_COLORS = ["黑色", "蓝色", "绿色", "白色", "黄色"]
PLATE_CHARS = "#京沪津渝冀晋蒙辽吉黑苏浙皖闽赣鲁豫鄂湘粤桂琼川贵云藏陕甘青宁新学警港澳挂使领民航危0123456789ABCDEFGHJKLMNPQRSTUVWXYZ险品"
MEAN_VALUE = 0.588
STD_VALUE = 0.193


def decode_plate(preds):
    previous = 0
    chars = []
    indices = []
    for index, value in enumerate(preds):
        if value != 0 and value != previous:
            chars.append(value)
            indices.append(index)
        previous = value
    return chars, indices


def image_processing(img, device):
    img = cv2.resize(img, (168, 48))
    img = np.reshape(img, (48, 168, 3))
    img = img.astype(np.float32)
    img = (img / 255.0 - MEAN_VALUE) / STD_VALUE
    img = img.transpose([2, 0, 1])
    tensor = torch.from_numpy(img).to(device)
    return tensor.view(1, *tensor.size())


def get_plate_result(img, device, model, is_color=False):
    input_tensor = image_processing(img, device)
    with torch.no_grad():
        if is_color:
            preds, color_preds = model(input_tensor)
            color_preds = torch.softmax(color_preds, dim=-1)
            color_conf, color_index = torch.max(color_preds, dim=-1)
            color_conf = float(color_conf.item())
            color_index = int(color_index.item())
        else:
            preds = model(input_tensor)
        preds = torch.softmax(preds, dim=-1)
        prob, index = preds.max(dim=-1)
    index = index.view(-1).detach().cpu().numpy()
    prob = prob.view(-1).detach().cpu().numpy()
    new_preds, new_index = decode_plate(index)
    char_prob = prob[new_index] if len(new_index) else np.array([])
    plate = "".join(PLATE_CHARS[int(i)] for i in new_preds)
    if is_color:
        return plate, char_prob, PLATE_COLORS[color_index], color_conf
    return plate, char_prob


def init_model(device, model_path, is_color=False):
    checkpoint = torch.load(model_path, map_location=device)
    model_state = checkpoint["state_dict"]
    cfg = checkpoint["cfg"]
    color_classes = 5 if is_color else 0
    model = myNet_ocr_color(num_classes=len(PLATE_CHARS), export=True, cfg=cfg, color_num=color_classes)
    model.load_state_dict(model_state, strict=False)
    model.to(device)
    model.eval()
    return model