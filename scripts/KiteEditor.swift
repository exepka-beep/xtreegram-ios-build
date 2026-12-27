
// Native settings sheet. Only Telegram Stars checkout leaves the editor.
@available(iOS 13.0, *)
private final class KiteEditor: UIViewController, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
    private let accountContext: AccountContext
    private let displayName: String
    private let didSave: ([String:Any]) -> Void
    private let hero = UIView(), picture = UIImageView(), circle = UILabel(), ornament = UIImageView(), frameArt = UIImageView(), nickname = UILabel(), subtitle = UILabel()
    private let back = CAGradientLayer(), ink = CAGradientLayer()
    private let demo = UILabel()
    private let choices = UISegmentedControl(items:["Аватар","Имя","Фон","Карта"])
    private let secondary = UISegmentedControl(items:["Рамки","Градиент"])
    private let bannerButton = UIButton(type:.system), pass = UIButton(type:.system), applyButton = UIButton(type:.system)
    private let gallery = UIScrollView()
    private let activity = UIActivityIndicatorView(style:.medium)
    private var network: Disposable?
    private var loaded=false, waiting=false, paid=false, all=false
    private var items=[[String:String]](), owned=Set<String>(), selected=[String:String]()
    private var revision=0
    private var bannerURL="", changed=false, original:UIImage?, zoom:CGFloat=1, center=CGPoint(x:0.5,y:0.5)
    private var imageURLs=[ObjectIdentifier:String]()
    private var tiles=[UIButton]()
    private var cells=[[String:String]]()
    private static let cache=NSCache<NSString,UIImage>()
    private var kind:String {
        let i=choices.selectedSegmentIndex
        return i==1 && secondary.selectedSegmentIndex==1 ? "gradient" : ["avatar","name","background","wallet"][max(0,i)]
    }
    private var locked:String? {
        return selected[kind].flatMap { allowed($0) ? nil : $0 } ?? selected.values.first(where:{ !self.allowed($0) })
    }
    private func allowed(_ code:String)->Bool { return code.isEmpty || all || owned.contains(code) }

    init(context:AccountContext, name:String, saved:@escaping ([String:Any])->Void) {
        self.accountContext=context
        self.displayName=name
        self.didSave=saved
        super.init(nibName:nil,bundle:nil)
    }
    required init?(coder:NSCoder){fatalError()}
    deinit { network?.dispose(); NotificationCenter.default.removeObserver(self) }

    override func viewDidLoad(){
        super.viewDidLoad()
        title="Оформление"
        navigationItem.leftBarButtonItem=UIBarButtonItem(barButtonSystemItem:.cancel,target:self,action:#selector(closeSheet))
        view.backgroundColor = .systemGroupedBackground
        for child:UIView in [hero,bannerButton,pass,choices,secondary,gallery,applyButton,activity] {view.addSubview(child)}
        hero.layer.addSublayer(back)
        hero.clipsToBounds=true
        for child:UIView in [picture,circle,ornament,frameArt,nickname,subtitle,demo] {hero.addSubview(child)}
        picture.contentMode = .scaleAspectFill
        picture.clipsToBounds=true
        circle.backgroundColor = .systemBlue
        circle.font = .systemFont(ofSize:32,weight:.medium)
        circle.text=String(displayName.prefix(1)).uppercased()
        circle.textColor = .white
        circle.clipsToBounds=true
        circle.layer.cornerRadius=36
        nickname.font = .systemFont(ofSize:21,weight:.semibold)
        nickname.text=displayName
        nickname.lineBreakMode = .byTruncatingTail
        hero.layer.addSublayer(ink)
        subtitle.font = .systemFont(ofSize:13)
        subtitle.adjustsFontSizeToFitWidth=true
        demo.font = .systemFont(ofSize:22,weight:.bold)
        demo.textColor = .white
        demo.layer.cornerRadius=15
        demo.clipsToBounds=true
        demo.text="💎 128,00 GRAM"
        for item in [circle,nickname,subtitle,demo]{item.textAlignment = .center}
        for item in [bannerButton,pass] {
            item.backgroundColor = .secondarySystemGroupedBackground
            item.layer.cornerRadius=11
            item.titleLabel?.font = .systemFont(ofSize:16)
        }
        applyButton.layer.cornerRadius=12
        applyButton.backgroundColor = .systemBlue
        applyButton.setTitleColor(.white,for:.normal)
        applyButton.titleLabel?.font = .systemFont(ofSize:17,weight:.semibold)
        pass.setTitle("KiteGrams Exclusive · 299 ⭐",for:.normal)
        choices.selectedSegmentIndex=0
        secondary.selectedSegmentIndex=0
        choices.addTarget(self,action:#selector(rebuild),for:.valueChanged)
        secondary.addTarget(self,action:#selector(rebuild),for:.valueChanged)
        bannerButton.addTarget(self,action:#selector(choosePhoto),for:.touchUpInside)
        pass.addTarget(self,action:#selector(buyPass),for:.touchUpInside)
        applyButton.addTarget(self,action:#selector(commitStyle),for:.touchUpInside)
        hero.addGestureRecognizer(UIPinchGestureRecognizer(target:self,action:#selector(pinch(_:))))
        hero.addGestureRecognizer(UIPanGestureRecognizer(target:self,action:#selector(pan(_:))))
        NotificationCenter.default.addObserver(self,selector:#selector(resumed),name:UIApplication.didBecomeActiveNotification,object:nil)
        refresh(false)
    }

    override func viewDidLayoutSubviews(){
        super.viewDidLayoutSubviews()
        let w=view.bounds.width, inset=view.safeAreaInsets, bottom=view.bounds.height-inset.bottom
        let compact=bottom-inset.top<610
        let h:CGFloat=compact ? 152 : min(226,w*0.58)
        hero.frame=CGRect(x:0,y:inset.top,width:w,height:h)
        back.frame=hero.bounds
        picture.frame=hero.bounds
        let cy=max(53,h*0.36)
        circle.frame=CGRect(x:w/2-36,y:cy-36,width:72,height:72)
        ornament.frame=KiteFrameLayout.avatar(circle.frame,value("avatar"))
        let tw=min(w-122,max(30,nickname.intrinsicContentSize.width+2))
        nickname.frame=CGRect(x:(w-tw)/2,y:cy+49,width:tw,height:26)
        frameArt.frame=KiteFrameLayout.ribbonRect(nickname.frame,width:w,height:38)
        ink.frame=nickname.frame
        ink.mask?.frame=ink.bounds
        subtitle.frame=CGRect(x:16,y:nickname.frame.maxY+3,width:w-32,height:18)
        demo.frame=CGRect(x:(w-h*1.35)/2,y:h*0.09,width:h*1.35,height:h*0.82)
        var y=hero.frame.maxY+6
        let gap:CGFloat=compact ? 4:8
        for item in [bannerButton,pass]{
            item.frame=CGRect(x:16,y:y,width:w-32,height:compact ? 36:43)
            y=item.frame.maxY+gap
        }
        choices.frame=CGRect(x:12,y:y,width:w-24,height:32)
        y=choices.frame.maxY+gap
        secondary.isHidden=choices.selectedSegmentIndex != 1
        if !secondary.isHidden{
            secondary.frame=CGRect(x:50,y:y,width:w-100,height:30)
            y=secondary.frame.maxY+gap
        }
        applyButton.frame=CGRect(x:16,y:bottom-56,width:w-32,height:48)
        gallery.frame=CGRect(x:12,y:y,width:w-24,height:max(0,applyButton.frame.minY-y-8))
        let count=kind=="name" ? 2:3
        let ww=floor((gallery.bounds.width-CGFloat(count-1)*7)/CGFloat(count))
        let hh=kind=="name" ? ww*0.55:ww
        for (i,tile) in tiles.enumerated(){
            tile.frame=CGRect(x:CGFloat(i%count)*(ww+7),y:CGFloat(i/count)*(hh+7),width:ww,height:hh)
            tile.viewWithTag(901)?.frame=tile.bounds.insetBy(dx:6,dy:6)
            tile.viewWithTag(902)?.frame=CGRect(x:ww-25,y:5,width:20,height:20)
            tile.layer.sublayers?.first(where:{$0.name=="swatch"})?.frame=tile.bounds.insetBy(dx:12,dy:16)
        }
        gallery.contentSize=CGSize(width:gallery.bounds.width,height:CGFloat((tiles.count+count-1)/count)*(hh+7))
        activity.center=gallery.center
    }

    private func call(_ body:[String:Any],done:@escaping ([String:Any])->Void) {
        guard !waiting, let bytes=try? JSONSerialization.data(withJSONObject:body),let json=String(data:bytes,encoding:.utf8) else {return}
        waiting=true
        activity.startAnimating()
        view.isUserInteractionEnabled=false
        let request=accountContext.engine.messages.invokeBotCustomMethod(botId:accountContext.account.peerId,method:"kite.profile.studio.v1",params:json)
        network?.dispose()
        network=(request |> deliverOnMainQueue).start(next:{ [weak self] value in
            guard let self else{return}
            self.idle()
            guard let res=(try? JSONSerialization.jsonObject(with:Data(value.utf8))) as? [String:Any] else {self.notice("Не удалось загрузить оформление");return}
            if let error=res["error"] as? String {self.notice(error);return}
            done(res)
        },error:{ [weak self] _ in
            self?.idle()
            self?.notice("Не удалось подключиться. Попробуй ещё раз.")
        })
    }
    private func idle(){
        waiting=false
        activity.stopAnimating()
        view.isUserInteractionEnabled=true
        applyButton.setTitle("Повторить",for:.normal)
        if loaded {preview()}
    }
    private func refresh(_ preserve:Bool){
        call(["op":"me"]){[weak self] d in
            guard let self else{return}
            self.loaded=true
            self.all=d["all"] as? Bool ?? false
            self.items=d["list"] as? [[String:String]] ?? []
            self.owned=Set(d["owned"] as? [String] ?? [])
            let style=d["style"] as? [String:Any]
            if !preserve{
                self.selected=d["selected"] as? [String:String] ?? [:]
                self.revision=d["revision"] as? Int ?? 0
                self.bannerURL=style?["banner"] as? String ?? ""
            }
            self.rebuild()
        }
    }
    @objc private func resumed(){if paid {paid=false;refresh(true)}}
    @objc private func closeSheet(){dismiss(animated:true)}
    private func notice(_ message:String){
        let alert=UIAlertController(title:nil,message:message,preferredStyle:.alert)
        alert.addAction(UIAlertAction(title:"OK",style:.default))
        present(alert,animated:true)
    }
    private func image(_ target:UIImageView,_ link:String?) {
        let key=ObjectIdentifier(target)
        if imageURLs[key]==link && target.image != nil && link != nil {return}
        imageURLs[key]=link
        target.image=nil
        guard let link,link.hasPrefix("https://kitegrams.duckdns.org/studio/"),let url=URL(string:link) else{return}
        if let img=Self.cache.object(forKey:link as NSString){target.image = target === frameArt ? KiteFrameLayout.ribbon(img) : img;return}
        URLSession.shared.dataTask(with:url){[weak self,weak target] bytes,_,_ in
            guard let bytes,bytes.count<1500000,let pic=UIImage(data:bytes) else{return}
            DispatchQueue.main.async{
                guard let self,let target,self.imageURLs[key]==link else{return}
                Self.cache.setObject(pic,forKey:link as NSString)
                target.image = target === self.frameArt ? KiteFrameLayout.ribbon(pic) : pic
            }
        }.resume()
    }
    private func paint(_ layer:CAGradientLayer,_ value:String?,animate:Bool=false){
        layer.removeAllAnimations()
        layer.colors=nil
        let colors=(value ?? "").split(separator:",").compactMap{ part -> CGColor? in
            guard let c=UInt32(part.dropFirst(),radix:16) else{return nil}
            return UIColor(red:CGFloat(c>>16)/255,green:CGFloat((c>>8)&255)/255,blue:CGFloat(c&255)/255,alpha:1).cgColor
        }
        guard colors.count>=2 else{return}
        layer.colors=colors
        layer.startPoint=CGPoint(x:0,y:0)
        layer.endPoint=CGPoint(x:1,y:0.5)
        if animate && !UIAccessibility.isReduceMotionEnabled{
            let a=CABasicAnimation(keyPath:"colors")
            a.toValue=Array(colors.reversed())
            a.autoreverses=true
            a.duration=3
            a.repeatCount = .infinity
            layer.add(a,forKey:"move")
        }
    }
    private func value(_ k:String)->String? { items.first(where:{$0["code"]==self.selected[k]})?["value"] }
    private func preview(){
        let card=kind=="wallet"
        demo.isHidden = !card
        for v:UIView in [circle,ornament,nickname,frameArt,subtitle,picture]{v.isHidden=card}
        ink.isHidden=card
        if card{
            demo.layer.sublayers?.filter{$0.name=="demo"}.forEach{$0.removeFromSuperlayer()}
            let g=CAGradientLayer()
            g.name="demo";g.frame=demo.bounds
            paint(g,value("wallet") ?? "#188aff,#0054e6")
            demo.layer.insertSublayer(g,at:0)
        }
        ornament.frame=KiteFrameLayout.avatar(circle.frame,value("avatar"))
        image(ornament,value("avatar"));image(frameArt,value("name"))
        if changed{imageURLs[ObjectIdentifier(picture)]=nil;picture.image=original == nil ? nil:crop()}
        else{image(picture,bannerURL)}
        let hasPhoto=original != nil || (!changed && !bannerURL.isEmpty)
        let colored=hasPhoto || value("background") != nil
        paint(back,card || hasPhoto ? nil:value("background"),animate:true)
        paint(ink,value("gradient"),animate:true)
        let mask=UILabel(frame:ink.bounds)
        mask.font=nickname.font;mask.text=displayName;mask.textAlignment = .center
        ink.mask=mask.layer
        nickname.textColor=ink.colors != nil ? .clear:(colored ? .white:.label)
        subtitle.textColor=colored ? .white:.secondaryLabel
        subtitle.text="в сети"
        bannerButton.setTitle(hasPhoto ? "Изменить баннер":"Установить баннер бесплатно",for:.normal)
        applyButton.setTitle(locked==nil ? "Применить":"Открыть за 99 ⭐",for:.normal)
    }
    @objc private func rebuild(){
        cells=[["title":"Нет","code":""]]+items.filter{$0["kind"]==self.kind}
        tiles.forEach{$0.removeFromSuperview()};tiles=[]
        for (i,item) in cells.enumerated(){
            let tile=UIButton(type:.custom), code=item["code"] ?? ""
            tile.tag=i
            tile.accessibilityLabel=item["title"]
            tile.backgroundColor = .secondarySystemGroupedBackground
            tile.layer.cornerRadius=12
            tile.addTarget(self,action:#selector(selectTile(_:)),for:.touchUpInside)
            if code.isEmpty{tile.setTitle("Нет",for:.normal);tile.setTitleColor(.secondaryLabel,for:.normal)}
            else if let url=item["value"],url.hasPrefix("https://"){
                let v=UIImageView();v.tag=901;v.contentMode = .scaleAspectFit
                tile.addSubview(v);image(v,url)
            }else{
                let g=CAGradientLayer();g.name="swatch";g.cornerRadius=10;paint(g,item["value"])
                tile.layer.addSublayer(g)
            }
            if !allowed(code){
                let lock=UIImageView(image:UIImage(systemName:"lock.circle.fill"))
                lock.tag=902;lock.tintColor = .label;lock.backgroundColor = .systemBackground;lock.layer.cornerRadius=10
                tile.addSubview(lock)
            }
            tiles.append(tile);gallery.addSubview(tile)
        }
        gallery.contentOffset = .zero
        view.setNeedsLayout();view.layoutIfNeeded()
        markTiles()
    }
    private func markTiles(){
        for (i,t) in tiles.enumerated(){
            t.layer.borderColor=UIColor.systemBlue.cgColor
            t.layer.borderWidth=cells[i]["code"]==(selected[kind] ?? "") ? 2:0
        }
        preview()
    }
    @objc private func selectTile(_ sender:UIButton){
        let code=cells[sender.tag]["code"] ?? ""
        selected[kind]=code.isEmpty ? nil:code
        if kind=="background" && !code.isEmpty {changed=true;original=nil}
        markTiles()
    }
    @objc private func buyPass(){buy("exclusive")}
    private func buy(_ code:String){
        let isPass=code=="exclusive"
        let title=isPass ? "KiteGrams Exclusive":items.first(where:{$0["code"]==code})?["title"]
        let alert=UIAlertController(title:title,message:isPass ? "Все оформления и тег 🏴‍☠️Exclusive на 30 дней. Без автопродления.":"Это оформление останется у тебя навсегда.",preferredStyle:.alert)
        alert.addAction(UIAlertAction(title:"Отмена",style:.cancel))
        alert.addAction(UIAlertAction(title:isPass ? "Купить за 299 ⭐":"Купить за 99 ⭐",style:.default){[weak self] _ in
            self?.call(["op":"invoice","code":code]){ [weak self] d in
                guard let self,let url=d["url"] as? String,url.hasPrefix("https://t.me/") else{return}
                self.paid=true
                self.accountContext.sharedContext.applicationBindings.openUrl(url)
            }
        })
        present(alert,animated:true)
    }
    @objc private func commitStyle(){
        if !loaded {refresh(false);return}
        if let code=locked{buy(code);return}
        var body:[String:Any]=["op":"save","revision":revision,"selected":selected]
        if changed {
            if original != nil {
                let image=crop()
                var jpeg: Data?
                for q: CGFloat in [0.83,0.70,0.56,0.42] {
                    if let data=image.jpegData(compressionQuality:q),data.count<430000 {
                        jpeg=data
                        break
                    }
                }
                guard let jpeg else { notice("Выбери другое фото");return }
                body["banner"]=jpeg.base64EncodedString()
            } else {body["banner"]=NSNull()}
        }
        call(body){[weak self] response in
            guard let self,let style=response["style"] as? [String:Any] else{return}
            self.didSave(style)
            self.closeSheet()
        }
    }
    @objc private func choosePhoto(){
        let options=UIAlertController(title:"Баннер профиля",message:"Перемести фото и измени масштаб двумя пальцами.",preferredStyle:.actionSheet)
        options.addAction(UIAlertAction(title:"Выбрать фото",style:.default){[weak self] _ in
            let picker=UIImagePickerController()
            picker.sourceType = .photoLibrary
            picker.delegate=self
            self?.present(picker,animated:true)
        })
        options.addAction(UIAlertAction(title:"Убрать баннер",style:.destructive){[weak self] _ in
            self?.changed=true;self?.original=nil;self?.preview()
        })
        options.addAction(UIAlertAction(title:"Отмена",style:.cancel))
        options.popoverPresentationController?.sourceView=bannerButton
        options.popoverPresentationController?.sourceRect=bannerButton.bounds
        present(options,animated:true)
    }
    func imagePickerControllerDidCancel(_ picker:UIImagePickerController){picker.dismiss(animated:true)}
    func imagePickerController(_ picker:UIImagePickerController,didFinishPickingMediaWithInfo info:[UIImagePickerController.InfoKey:Any]){
        picker.dismiss(animated:true)
        guard let photo=info[.originalImage] as? UIImage else{return}
        if !all { selected=selected.filter { self.allowed($0.value) } }
        original=photo;changed=true;zoom=1;center=CGPoint(x:0.5,y:0.5)
        selected["background"]=nil;choices.selectedSegmentIndex=2;rebuild()
    }
    private func crop()->UIImage{
        guard let photo=original else{return UIImage()}
        let format=UIGraphicsImageRendererFormat();format.scale=1;format.opaque=true
        let scale=max(900/photo.size.width,540/photo.size.height)*zoom
        let w=photo.size.width*scale,h=photo.size.height*scale
        return UIGraphicsImageRenderer(size:CGSize(width:900,height:540),format:format).image{ _ in
            photo.draw(in:CGRect(x:(900-w)*center.x,y:(540-h)*center.y,width:w,height:h))
        }
    }
    @objc private func pinch(_ g:UIPinchGestureRecognizer){
        guard original != nil else{return}
        zoom=max(1,min(4,zoom*g.scale));g.scale=1;picture.image=crop()
    }
    @objc private func pan(_ g:UIPanGestureRecognizer){
        guard original != nil else{return}
        let delta=g.translation(in:hero);g.setTranslation(.zero,in:hero)
        center.x=min(1,max(0,center.x-delta.x/hero.bounds.width))
        center.y=min(1,max(0,center.y-delta.y/hero.bounds.height))
        picture.image=crop()
    }
}
